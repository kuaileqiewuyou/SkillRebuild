"""封闭课堂的隔离、笔记版本与恢复测试。仅使用内存桩和临时目录。"""

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from skillrebuild.agents.notes import Draft
from skillrebuild.agents.student import ShadowAgent
from skillrebuild.model_outputs import Recorder
from skillrebuild.model_study import Plan, Study
from skillrebuild.quiz_model import Reply, token_counts
from skillrebuild.sea_tasks import SKILLS
from skillrebuild.toy_rubrics import choices, manual, question_text


class NotebookModel:
    """每次书写分配唯一笔记，答题只取决于收到的文字和角色。"""

    def __init__(self, invalid=(), regress=False):
        self.invalid = invalid
        self.regress = regress
        self.writes = 0
        self.calls = []

    def write(self, role, lesson):
        self.writes += 1
        self.calls.append((role, lesson))
        text = json.dumps({"analysis": "本题与上题有差异。", "skill": f"课堂笔记第{self.writes}版。"})
        draft = Draft.parse("格式错误" if self.writes in self.invalid else text)
        return Reply([], token_counts({}), "mock", draft)

    def answer(self, role, sheet, sizes):
        self.calls.append((role, sheet))
        card = sheet.splitlines()[1]
        learned = card.startswith("课堂笔记第")
        code = 1 if role == "original" or learned else 2
        answers = [code] * len(sizes)
        if self.regress and learned and len(sizes) == 2:
            answers[0] = 2
        return Reply(answers, token_counts({}), "mock")


class ClassroomAgents(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def run_lesson(self, model, plan=Plan(pilot=True, interval=1)):
        rec = Recorder(model, self.folder, plan.upper, quiet=True)
        study = Study(plan, rec)
        output = study.run()
        return rec, study, output

    def test_private_cards_and_disjoint_notes(self):
        model = NotebookModel()
        plan = Plan(budget=2, interval=1)
        rec, study, _ = self.run_lesson(model, plan)
        cards = {s: manual(s) for s in plan.skills}
        held_out = [question_text(s, q) for s in plan.skills for q in SKILLS[s]["test"]]
        versions = {}
        written = set()
        grading = False
        for row, (role, body) in zip(rec.rows, model.calls, strict=True):
            self.assertEqual(row["role"], role)
            skill, trial, point = row["skill"], row["trial"], row["point"]
            if row["stage"] == "开发":
                self.assertFalse(grading)
                self.assertFalse(any(question in body for question in held_out))
            else:
                grading = True
            if role == "original":
                self.assertIn(cards[skill], body)
                self.assertNotIn("课堂笔记第", body)
                continue
            self.assertFalse(any(card in body for card in cards.values()))
            if role == "plain":
                self.assertTrue(grading)
                self.assertNotIn("课堂笔记第", body)
                continue
            key = (skill, trial, role)
            notes = versions.setdefault(key, {0: ""})
            if "draft" in row:
                self.assertFalse(grading)
                lesson = json.loads(body)
                self.assertEqual(set(lesson), {"练习", "当前笔记", "已学例题"})
                self.assertEqual(lesson["当前笔记"], notes[point - 1])
                self.assertEqual(len(lesson["已学例题"]), point)
                for item in lesson["已学例题"]:
                    self.assertEqual(set(item), {"题面", "教师选择", "我的选择"})
                    question = next(
                        q for q in SKILLS[skill]["dev"] if question_text(skill, q) == item["题面"]
                    )
                    self.assertEqual(item["教师选择"], choices(skill, question)[0])
                note = row["draft"]["skill"]
                self.assertNotIn(note, written)
                written.add(note)
                notes[point] = note
            else:
                # 当轮首次作答用上一次笔记，复核和评分精确使用各自版本。
                saved_point = point - 1 if row["purpose"] == "当前题" else point
                self.assertEqual(body.splitlines()[1], notes[saved_point] or "无额外说明。")
        self.assertEqual(len(versions), 3 * 3 * 2)
        self.assertEqual(len(written), 3 * 3 * 2 * 2)
        self.assertEqual(len(study.details), 3 * 3 * 24 * (2 + 2 * len(plan.points)))

    def test_failed_writing_never_synthesizes_rules(self):
        model = NotebookModel(invalid={1, 2, 4})
        rec, _, result = self.run_lesson(model)
        run = result[0]["runs"][0]
        for failed in [*run["basic"]["rounds"], run["review"]["rounds"][1]]:
            self.assertEqual(failed["decision"], "不采用")
            self.assertTrue(failed["writing_error"])
            self.assertFalse(failed["candidate"])
        self.assertEqual([r["retained"] for r in run["basic"]["rounds"]], ["", ""])
        self.assertEqual([r["retained"] for r in run["review"]["rounds"]], ["课堂笔记第3版。"] * 2)
        self.assertEqual(sum(r["purpose"] == "候选复核" for r in rec.rows), 1)
        self.assertEqual(sum("draft" in r for r in rec.rows), 4)
        root = self.folder / "skills" / "tide"
        self.assertFalse(list((root / "basic").rglob("SKILL.md")))
        last = root / "review" / "trial-01" / "round-02"
        self.assertFalse((last / "candidate" / "SKILL.md").exists())
        self.assertIn("课堂笔记第3版。", (last / "retained" / "SKILL.md").read_text(encoding="utf-8"))

    def test_grading_reuses_only_accepted_snapshot(self):
        model = NotebookModel(regress=True)
        rec, study, result = self.run_lesson(model)
        run = result[0]["runs"][0]
        self.assertEqual(run["basic"]["rounds"][1]["decision"], "采用")
        self.assertEqual(run["review"]["rounds"][1]["decision"], "回退")
        self.assertEqual(run["review"]["rounds"][1]["candidate"], "课堂笔记第4版。")
        self.assertEqual(run["review"]["rounds"][1]["retained"], "课堂笔记第3版。")
        graded = {
            (role, r["point"]): text.splitlines()[1]
            for r, (role, text) in zip(rec.rows, model.calls, strict=True)
            if r["stage"] == "留出评分" and role in ("basic", "review")
        }
        self.assertEqual(graded[("basic", 2)], "课堂笔记第2版。")
        self.assertEqual(graded[("review", 2)], "课堂笔记第3版。")
        for role in ("basic", "review"):
            self.assertEqual(graded[(role, 0)], "无额外说明。")
            scores = [r[7] for r in study.details if r[2] == role]
            self.assertEqual(scores, ["中位"] * 6 + ["低位"] * 12)

    def test_replay_stops_after_writer_and_detects_modified_draft(self):
        full = NotebookModel()
        rec, _, expected = self.run_lesson(full)
        lines = rec.path.read_text(encoding="utf-8").splitlines()
        n = next(i for i, r in enumerate(rec.rows, 1) if "draft" in r)
        rec.path.write_text("\n".join(lines[:n]) + "\n", encoding="utf-8")
        resumed = NotebookModel()
        resumed.writes = 1
        _, _, actual = self.run_lesson(resumed)
        self.assertEqual(actual, expected)
        self.assertEqual(resumed.calls, full.calls[n:])
        tampered = json.loads(lines[n - 1])
        tampered["draft"]["skill"] = "内容已更改。"
        lines[n - 1] = json.dumps(tampered)
        rec.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        retry = NotebookModel()
        with self.assertRaises(ValueError):
            self.run_lesson(retry)
        self.assertEqual(retry.calls, [])

    def test_student_rejects_held_out_tasks_and_unknown_labels(self):
        def unexpected(*args):
            self.fail("不应为非法输入请求答题或撰写笔记")

        student = ShadowAgent("tide", unexpected, unexpected)
        test = SKILLS["tide"]["test"][0]
        with self.assertRaises(ValueError):
            student.attempt(test)
        with self.assertRaises(ValueError):
            student.learn(test, "低位", None)
        with self.assertRaises(ValueError):
            student.learn(SKILLS["tide"]["dev"][0], "非选项文本", None)
        self.assertEqual(student.examples, [])
        self.assertEqual(student.snapshots, {0: ""})

    def test_draft_accepts_only_bounded_plain_text(self):
        for value in (
            "",
            None,
            ["低位"],
            "---\nname: x",
            "有控制符\x00",
            "<b>标签</b>",
            "链接 https://invalid.example",
            "```text\n笔记\n```",
            "笔" * 1801,
        ):
            with self.subTest(value=str(value)[:24]):
                draft = Draft.parse(json.dumps({"analysis": "对照摘要", "skill": value}))
                self.assertTrue(draft.error)
                self.assertEqual((draft.analysis, draft.skill), ("", ""))
        raw = json.dumps({"analysis": "对照摘要", "skill": "复习这道题。\r\n检查答案。"})
        self.assertEqual(Draft.parse(raw), Draft("对照摘要", "复习这道题。\n检查答案。"))


if __name__ == "__main__":
    unittest.main()
