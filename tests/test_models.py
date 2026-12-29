"""离线接口契约测试。绝不读取用户配置，不连接任何真实服务。"""
from collections import Counter
from copy import deepcopy
import csv
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

import httpx
from langsmith import tracing_context

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from skillrebuild import model_config as cfg
from skillrebuild.agents.notes import Draft
from skillrebuild.model_outputs import Recorder, report
from skillrebuild.model_study import Plan, Study, decide
from skillrebuild.quiz_model import Classroom, ModelError, Reply, parse_answers, token_counts
from skillrebuild.classroom_bank import SKILLS
from skillrebuild.sea_tasks import baseline, target
from skillrebuild.toy_rubrics import question_text, choices, manual, feature


def dummy():
    x = json.loads(cfg.TEMPLATE.read_text(encoding="utf-8"))
    x["models"]["main"]["model"] = "offline-self-test"
    return x


class OfflineSheet:
    """只用于检查计数、评分、断点和展示。按选项编号返回预制答卷。"""
    def __init__(self):
        self.sent = 0

    def write(self,role,lesson):
        self.sent += 1
        n = len(json.loads(lesson)["已学例题"])
        return Reply([], token_counts({}), "offline-self-test", Draft("仅供测试",f"本组第 {n} 轮模拟笔记"))

    def answer(self, role, text, sizes):
        self.sent += 1
        ids = []
        skill = next(k for k,v in SKILLS.items() if text.startswith(v["title"]))
        bank = SKILLS[skill]
        all_questions = bank["dev"] + bank["test"] + bank.get("pilot", ())
        questions = sorted((q for q in all_questions if question_text(skill,q) in text),
                           key=lambda q: text.index(question_text(skill,q)))
        assert len(questions) == len(sizes)
        assert (manual(skill) in text) == (role == "original")
        for i,q in enumerate(questions):
            value = target(skill,q)
            if role=="plain" or (role in ("basic","review") and (text.splitlines()[1]=="无额外说明。" or
                    q in bank["test"] and i%(3 if role=="basic" else 5)==0)):
                value = baseline(skill,q)
            ids.append(choices(skill,q).index(value)+1)
        return Reply(ids, token_counts({}), "offline-self-test")


class ModelTests(unittest.TestCase):
    def test_validation(self):
        config = dummy()
        self.assertTrue(cfg.comparable(config))
        config["models"]["two"] = {**config["models"]["main"],"model":"second-model"}
        config["agents"]["basic"] = "two"
        self.assertFalse(cfg.comparable(config))
        for change in (dict(key_env="sk-not-a-name"),dict(base_url="http://example.org/v1"),
                       dict(base_url="https://user:secret@example.org"),dict(temperature=float("nan")),
                       dict(model=""),dict(api_key="do-not-store"),dict(timeout=-1)):
            bad = deepcopy(config)
            bad["models"]["main"].update(change)
            with self.assertRaises(ValueError):
                cfg.validate_config(bad)
        with tempfile.TemporaryDirectory() as tmp, patch.object(cfg,"CONFIG_PATH",Path(tmp)/"test.json"):
            cfg.save_config(config)
            self.assertEqual(cfg.read_config(),config)

    def test_legacy_settings_do_not_override_service_defaults(self):
        expected = dummy()
        expected["models"]["two"] = expected["models"]["main"].copy()
        expected["agents"]["review"] = "two"
        legacy = deepcopy(expected)
        legacy["models"]["main"].update(temperature=0.0, max_tokens=512, timeout=90)
        legacy["models"]["two"].update(temperature=0.8, max_tokens=3000, timeout=45)
        self.assertTrue(cfg.comparable(legacy))
        self.assertEqual(cfg.profiles(legacy), cfg.profiles(expected))
        with tempfile.TemporaryDirectory() as tmp, patch.object(cfg, "CONFIG_PATH", Path(tmp)/"old.json"):
            old = json.dumps(legacy)
            cfg.CONFIG_PATH.write_text(old, encoding="utf-8")
            self.assertEqual(cfg.read_config(), expected)
            self.assertEqual(cfg.CONFIG_PATH.read_text(encoding="utf-8"), old)
            cfg.save_config(legacy)
            self.assertEqual(json.loads(cfg.CONFIG_PATH.read_text(encoding="utf-8")), expected)
        self.assertEqual(set(cfg.default_profile()), {"base_url", "model", "key_env"})

    def test_interface(self):
        config = dummy()
        config["models"]["main"].update(key_env="TEST_KEY", base_url="https://example.invalid/v1",
                                         temperature=0.7, max_tokens=512, timeout=45)
        calls = []
        def callback(req):
            calls.append(1)
            self.assertEqual(req.url.path, "/v1/chat/completions")
            self.assertEqual(req.headers["Authorization"], "Bearer test-value")
            data = json.loads(req.content)
            self.assertEqual(set(data), {"model", "messages", "stream"})
            self.assertEqual(req.extensions["timeout"]["read"], cfg.CLIENT_TIMEOUT_SECONDS)
            self.assertEqual(data["model"], "offline-self-test")
            self.assertEqual(len(data["messages"]), 2)
            if len(calls)>1:
                return httpx.Response(401, text="secret test-value")
            return httpx.Response(200, json={
                "choices":[{"message":{"content":"[2]"}}],"model":"custom-model",
                "usage":{"prompt_tokens":24,"completion_tokens":2}})
        client = Classroom(config, {"TEST_KEY":"test-value"}, transport=httpx.MockTransport(callback))
        with tracing_context(enabled=False):
            try:
                reply=client.check("original")
                self.assertEqual(reply.ids,[2])
                self.assertEqual(reply.usage["total_tokens"],26)
                with self.assertRaises(ModelError) as ctx:
                    client.check("review")
                self.assertNotIn("test-value",str(ctx.exception))
                self.assertEqual(len(calls),2)
            finally:
                client.close()

    def test_closed_bank(self):
        for k, v in SKILLS.items():
            self.assertEqual(set(feature(k,q) for q in v["dev"]),set(feature(k,q) for q in v["test"]))
            for q in v["dev"]+v["test"]:
                self.assertIn(target(k,q), choices(k,q))
                self.assertIn(baseline(k,q), choices(k,q))
        self.assertEqual(parse_answers("2",[3]),[2])
        self.assertEqual(parse_answers("[true, 2, 6]",[3,3,3]),[None,2,None])
        self.assertEqual(parse_answers("other",[3]),[None])
        self.assertEqual(parse_answers("[1,2]",[3]),[None])
        self.assertEqual(decide(True, True, {"x"}, 0)[0], "回退")
        self.assertEqual(decide(False, True, {"x"}, 0)[0], "采用")
        self.assertEqual(decide(True, True, {"x"}, 1)[0], "采用")

    def test_full(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            p = Plan()
            self.assertEqual(p.upper,1296)
            rec = Recorder(OfflineSheet(),folder,p.upper,True)
            exp = Study(p,rec)
            skills=exp.run()
            self.assertLessEqual(rec.pos,1296)
            self.assertEqual(sum("draft" in row for row in rec.rows),216)
            self.assertEqual(len(exp.versions),216)
            self.assertEqual(len(exp.devrows),216)
            self.assertEqual(len(exp.details),2592)
            self.assertEqual(len(exp.totals),36)
            stages=Counter((r["role"],r["stage"]) for r in rec.rows)
            self.assertEqual(stages["original","开发"],216)
            self.assertTrue(all(r["stage"]=="留出评分" for r in rec.rows[-432:]))
            self.assertTrue(all(r["stage"]=="开发" for r in rec.rows[:-432]))
            self.assertEqual(sum(u["missing"] for u in rec.summary()),rec.pos)
            for skill in skills:
                for item in skill["runs"]:
                    self.assertEqual(item["original"],24)
                    a,b=item["basic"],item["review"]
                    self.assertEqual([x["question"] for x in a["rounds"]],[x["question"] for x in b["rounds"]])
                    for run in (a,b):
                        self.assertEqual([s["calls"] for s in run["steps"]],p.points)
                        self.assertEqual(run["first80"],next((s["calls"] for s in run["steps"] if s["rate"]>=.8),None))
            html=report(folder,exp,skills,dummy(),fixture=True).read_text(encoding="utf-8")
            self.assertNotIn("__MODEL_RESULTS__",html)
            self.assertIn('"mode": "协议自测"',html)
            self.assertEqual(len(list(folder.glob("*.csv"))),8)
            for file in folder.glob("*.csv"):
                with file.open(encoding="utf-8-sig",newline="") as f:
                    rows=csv.reader(f)
                    cols=len(next(rows))
                    self.assertTrue(all(len(row)==cols for row in rows))

    def test_pilot_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            plan=Plan(pilot=True)
            self.assertEqual(plan.upper,22)
            first=Recorder(OfflineSheet(),folder,22,True)
            expected=Study(plan,first).run()
            data=first.path.read_text(encoding="utf-8").splitlines(keepends=True)
            first.path.write_text("".join(data[:4]),encoding="utf-8")
            client=OfflineSheet()
            rec=Recorder(client,folder,22,True)
            self.assertEqual(Study(plan,rec).run(),expected)
            self.assertEqual(client.sent,first.pos-4)
            with self.assertRaises(ValueError):
                Study(Plan(pilot=True,seed=999),Recorder(client,folder,22,True)).run()


if __name__ == "__main__":
    unittest.main()
