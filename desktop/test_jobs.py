"""桌面任务测试。仅使用临时目录和内存中的模拟服务。"""

import csv
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

PROJECT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PROJECT), str(PROJECT / "src")]
from desktop import jobs
from skillrebuild import model_outputs
from skillrebuild.classroom_bank import SKILLS
from skillrebuild.model_config import TEMPLATE
from skillrebuild.quiz_model import Classroom, ModelError
from skillrebuild.toy_rubrics import question_text


class JobTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(model_outputs, "OUTPUT", self.root / "模型结果"))
        self.events = []
        self.sent = []
        self.drafts = None
        self.answers = {}
        self.numeric_sheets = 0
        self.config = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        self.config["models"]["main"].update(
            base_url="https://example.invalid/v1", key_env="DEMO_VAR", model="demo"
        )

        def factory(config, secrets):
            return Classroom(config, secrets, transport=httpx.MockTransport(self.handle))

        self.factory = self.enterContext(patch.object(jobs, "Classroom", side_effect=factory))

    def handle(self, request):
        self.assertEqual(request.headers["Authorization"], "Bearer test-only-value")
        body = json.loads(request.content)
        self.sent.append(body["model"])
        if body["model"] == "denied":
            return httpx.Response(401, text="test-only-value")
        text = body["messages"][-1]["content"]
        count = re.search(r"请依次返回 (\d+) 个", text)
        ids = [1] * int(count[1]) if count else [2]
        if "SKILL.md" in body["messages"][0]["content"]:
            ids = {"analysis": "测试差异", "skill": f"测试课堂笔记第{len(self.sent)}轮"}
            if self.drafts is not None:
                ids = next(self.drafts)
        elif count and "数值填空题" in text:
            self.assertNotIn("本组共用选项", text)
            self.assertNotIn("选项编号", text)
            self.numeric_sheets += 1
            ids = [57] * int(count[1])
        elif len(self.sent) in self.answers:
            ids = self.answers[len(self.sent)]
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(ids)}}], "model": body["model"]}
        )

    def job(self, mode, **opts):
        params = dict(
            config=None if mode == "offline" else self.config,
            secrets={"DEMO_VAR": "test-only-value"},
            seed=42,
            budget=12,
            interval=3,
            resume=False,
            progress=lambda *event: self.events.append(event),
            cancelled=lambda: False,
        )
        return jobs.run_job(mode, **{**params, **opts})

    def test_no_rule_fallback(self):
        for invalid in ("offline", "unknown"):
            with self.assertRaises(ValueError):
                self.job(invalid)
        self.assertFalse(list(self.root.iterdir()))
        self.factory.assert_not_called()

    def test_cancel_before_start(self):
        with self.assertRaises(jobs.Cancelled):
            self.job("full", cancelled=lambda: True)
        self.assertFalse(list(self.root.iterdir()))
        self.factory.assert_not_called()

    def test_check_only_bound_profiles_and_sanitize_errors(self):
        models = self.config["models"]
        for name in ("other", "unused"):
            models[name] = {**models["main"], "model": name}
        self.config["agents"]["review"] = "other"
        path, message = self.job("check")
        self.assertIsNone(path)
        self.assertIn("2", message)
        self.assertCountEqual(self.sent, ["demo", "other"])
        models["main"]["model"] = "denied"
        with self.assertRaises(ModelError) as exc:
            self.job("check")
        self.assertIn("401", str(exc.exception))
        self.assertNotIn("test-only-value", str(exc.exception) + str(self.events))
        self.assertCountEqual(self.sent[2:], ["denied", "other"])
        self.assertFalse(list(self.root.iterdir()))

    def test_cancel_check_closes_client(self):
        self.config["models"]["other"] = {**self.config["models"]["main"], "model": "other"}
        self.config["agents"]["review"] = "other"
        with patch.object(Classroom, "close", autospec=True, side_effect=Classroom.close) as close:
            with self.assertRaises(jobs.Cancelled):
                self.job("check", cancelled=lambda: bool(self.sent))
            close.assert_called_once()
            self.assertFalse(close.call_args.args[0].keys)
        self.assertEqual(len(self.sent), 1)

    def test_pilot_cancel_and_resume(self):
        events = []
        with self.assertRaises(jobs.Cancelled):
            self.job("pilot", cancelled=lambda: len(self.sent) >= 3, activity=events.append)
        self.assertEqual(len(self.sent), 3)
        self.assertEqual(events[-1]["kind"], "write_done")
        self.assertFalse(any(e["replay"] for e in events))
        folder = next((self.root / "模型结果").iterdir())
        self.assertTrue((folder / "未完成.json").exists())
        with self.assertRaisesRegex(ValueError, "未完成批次"):
            self.job("pilot", resume=True, seed=119)
        self.assertEqual(len(self.sent), 3)
        self.events.clear()
        resumed = []
        path, message = self.job("pilot", resume=True, activity=resumed.append)
        self.assertEqual([e for e in resumed if e["replay"]], [dict(e, replay=True) for e in events])
        self.assertEqual(resumed[len(events)]["kind"], "test_start")
        self.assertEqual(path.parent, folder)
        self.assertTrue((folder / "实验参数.json").exists())
        with (folder / "逐题结果.csv").open(encoding="utf-8-sig", newline="") as stream:
            questions = {row["题目"] for row in csv.DictReader(stream)}
        tide = SKILLS["tide"]
        self.assertEqual(questions, {question_text("tide", q) for q in tide["pilot"]})
        self.assertTrue(questions.isdisjoint(question_text("tide", q) for q in tide["test"]))
        self.assertNotIn("test-only-value", path.read_text(encoding="utf-8"))
        self.assertIn("复用 3 条", message)
        lines = (folder / "逐次调用.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), len(self.sent))
        self.assertEqual(self.events[-1][:2], (len(lines), 22))
        self.assertLessEqual(len(lines), 22)
        self.assertIn("留出评分", self.events[-1][2])
        self.events.clear()
        self.job("pilot", interval=1)
        self.assertEqual(self.events[0][:2], (0, 24))

    def test_live_pilot_shows_only_current_learning_answers_and_aggregate_scores(self):
        events = []
        path, _ = self.job("pilot", activity=events.append)
        kinds = ["target_start", "target_done", "attempt_start", "attempt_done",
                 "write_start", "write_done", "test_start", "test_done", "decision"]
        self.assertEqual([e["kind"] for e in events], kinds * 4 + ["score_start", "score_done"] * 6)
        self.assertEqual(len(self.sent), 22)
        for e in events:
            self.assertEqual((e["skill"], e["trial"], e["replay"]), ("tide", 1, False))
        for i, method in enumerate(("basic", "basic", "review", "review")):
            point = i % 2 + 1
            group = events[i * 9 : (i + 1) * 9]
            for e in group:
                self.assertEqual((e["method"], e["point"]), (method, point))
                self.assertEqual(e["role"], "original" if e["kind"].startswith("target") else method)
            item = group[-1]["item"]
            decision = path.parent / "skills" / "tide" / method / "trial-01" / f"round-{point:02d}" / "decision.json"
            self.assertEqual(item, json.loads(decision.read_text(encoding="utf-8")))
            self.assertEqual(group[0]["question"], item["question"])
            self.assertEqual(group[1]["answer"], item["target"])
            self.assertEqual([group[k]["answer"] for k in (1, 3, 7)], ["低位"] * 3)
            self.assertEqual(group[5]["analysis"], item["analysis"])
            self.assertEqual(group[5]["candidate"], item["candidate"])
            self.assertEqual(group[5]["error"], "")
        pairs = [("original", 0), ("plain", 0), ("basic", 0), ("basic", 2), ("review", 0), ("review", 2)]
        scores = events[36:]
        self.assertEqual([(e["role"], e["point"]) for e in scores[1::2]], pairs)
        for start, end in zip(scores[::2], scores[1::2]):
            self.assertEqual(start["total"], 6)
            self.assertEqual(end, dict(start, kind="score_done", hits=end["hits"]))
            self.assertIn(end["hits"], range(7))
            self.assertEqual(set(start), {"kind", "skill", "trial", "role", "method", "point", "replay", "total"})
        for private in ("test-only-value", "example.invalid", "DEMO_VAR", "SKILL.md", "已学例题"):
            self.assertNotIn(private, str(events))
        for question in SKILLS["tide"]["pilot"]:
            self.assertNotIn(question_text("tide", question), str(events))

    def test_unchanged_or_invalid_skill_has_no_candidate_test(self):
        draft = {"analysis": "保留本轮方法", "skill": "相同的测试笔记"}
        self.drafts = iter([draft, draft, {}, draft])
        events = []
        self.job("pilot", activity=events.append)
        self.assertEqual(len(self.sent), 20)
        self.assertEqual([(e["role"], e["point"]) for e in events if e["kind"] == "test_start"],
                         [("basic", 1), ("review", 2)])
        self.assertEqual([e["item"]["decision"] for e in events if e["kind"] == "decision"],
                         ["采用", "保持", "不采用", "采用"])
        writes = [e for e in events if e["kind"] == "write_done"]
        self.assertTrue(writes[2]["error"])
        self.assertFalse(writes[2]["candidate"])

    def test_review_rollback_shows_what_was_kept(self):
        # 两组在第 2 轮的新笔记都答对当前题，却答错旧题。两次决策应不同。
        self.answers = {8: [2, 1], 16: [2, 1]}
        events = []
        self.job("pilot", activity=events.append)
        first, basic, previous, review = [e["item"] for e in events if e["kind"] == "decision"]
        self.assertEqual((basic["decision"], review["decision"]), ("采用", "回退"))
        self.assertEqual(basic["retained"], basic["candidate"])
        self.assertNotEqual(basic["retained"], first["retained"])
        self.assertEqual(review["retained"], previous["retained"])
        self.assertNotEqual(review["retained"], review["candidate"])
        self.assertTrue(review["candidate_losses"])
        self.assertEqual([e["answer"] for e in events if e["kind"] == "test_done"], ["低位"] * 4)

    def test_activity_cannot_change_saved_report(self):
        def observer(event):
            if event["kind"] == "decision":
                event["item"]["retained"] = "界面不应写入这里"
                event["item"]["candidate_losses"].append("界面不应写入这里")
            event.clear()

        path, _ = self.job("pilot", activity=observer)
        self.assertNotIn("界面不应写入这里", path.read_text(encoding="utf-8"))

    def test_failed_request_does_not_emit_a_result(self):
        self.config["models"]["main"]["model"] = "denied"
        events = []
        with self.assertRaises(ModelError):
            self.job("pilot", activity=events.append)
        self.assertEqual([e["kind"] for e in events], ["target_start"])
        self.assertNotIn("test-only-value", str(events))

    def test_resume_exact_batch(self):
        for limit in (2, 5):
            with self.assertRaises(jobs.Cancelled):
                self.job("pilot", cancelled=lambda limit=limit: len(self.sent) >= limit)
        first, second = sorted((self.root / "模型结果").iterdir())
        with self.assertRaisesRegex(ValueError, "不一致"):
            self.job("pilot", seed=999, resume=first)
        self.assertEqual(len(self.sent), 5)
        path, note = self.job("pilot", resume=first)
        self.assertEqual(path.parent, first)
        self.assertIn("复用 2 条", note)
        self.assertTrue((second / "未完成.json").exists())
        self.assertFalse((first / "未完成.json").exists())

    def test_full(self):
        events = []
        path, note = self.job("full", budget=1, activity=events.append)
        scores = [e for e in events if e["kind"] == "score_done"]
        self.assertEqual(len(scores), 3 * 3 * 6)
        self.assertTrue(all(e["total"] == 24 and 0 <= e["hits"] <= 24 for e in scores))
        self.assertEqual({e["answer"] for e in events if e["kind"] == "target_done" and e["skill"] == "buoy"},
                         {"57"})
        self.assertTrue(path.is_file())
        self.assertIn("复查组回退 0 次", note)
        self.assertIn("目标对同题作答不一致 0 次", note)
        self.assertGreater(self.numeric_sheets, 0)
        self.assertTrue((path.parent / "配对比较.csv").is_file())
        self.assertTrue((path.parent / "留出分项.csv").is_file())
        self.assertEqual(self.events[-1][:2], (len(self.sent), 288))
        self.assertLessEqual(len(self.sent), 288)

    def test_flag_only_resume_in_the_middle_of_scoring(self):
        # 6 个学习轮次占 24 次请求。目标卷完整保存，无技能卷仅留下两批。
        events = []
        with self.assertRaises(jobs.Cancelled):
            self.job("full", budget=1, only_skill="flag", activity=events.append,
                     cancelled=lambda: len(self.sent) >= 30)
        self.assertEqual((events[-1]["kind"], events[-1]["role"]), ("score_start", "plain"))
        folder = next((self.root / "模型结果").iterdir())
        with self.assertRaisesRegex(ValueError, "不一致"):
            self.job("full", budget=1, only_skill="tide", resume=folder)
        self.assertEqual(len(self.sent), 30)
        events.clear()
        path, _ = self.job("full", budget=1, only_skill="flag", resume=folder, activity=events.append)
        self.assertEqual(path.parent, folder)
        self.assertEqual(self.events[-1][:2], (96, 96))
        self.assertEqual(len(self.sent), 96)
        self.assertEqual(len(events), 6 * 9 + 18 * 2)
        self.assertEqual({e["skill"] for e in events}, {"flag"})
        self.assertEqual({e["trial"] for e in events}, {1, 2, 3})
        self.assertTrue(all(e["replay"] for e in events[:56]))
        self.assertFalse(any(e["replay"] for e in events[56:]))
        rounds = [e for e in events if e["kind"] == "decision"]
        self.assertEqual([e["method"] for e in rounds], ["basic", "review"] * 3)
        scores = [e for e in events if e["kind"] == "score_done"]
        self.assertEqual([e["role"] for e in scores], ["original", "plain", "basic", "basic", "review", "review"] * 3)
        self.assertTrue(all(e["total"] == 24 for e in scores))

    def test_reject_previous_protocol_before_sending(self):
        with self.assertRaises(jobs.Cancelled):
            self.job("pilot", cancelled=lambda: bool(self.sent))
        marker = next((self.root / "模型结果").glob("*/未完成.json"))
        data = json.loads(marker.read_text(encoding="utf-8"))
        self.assertEqual(data["protocol"], "ocean-notes-v3")
        data["protocol"] = "ocean-notes-v2"
        marker.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "协议不同"):
            self.job("pilot", resume=marker.parent)
        self.assertEqual(len(self.sent), 1)


if __name__ == "__main__":
    unittest.main()
