"""评测口径和离线报告验收。所有答卷为预设的程序测试输入。"""

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parents[1])]
from skillrebuild.classroom_bank import SKILLS, validate_bank
from skillrebuild.evaluation import diagnostics, simple_bounds
from skillrebuild.model_outputs import Recorder, report
from skillrebuild.model_study import Plan, Study
from skillrebuild.quiz_model import make_sheet, parse_answers
from skillrebuild.toy_rubrics import question_text
from tests.test_classroom_agents import NotebookModel
from tests.test_models import OfflineSheet, dummy


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def simulate(self, model, plan):
        recorder = Recorder(model, self.folder, plan.upper, quiet=True)
        study = Study(plan, recorder)
        skills = study.run()
        return study, skills, diagnostics(skills, study.details, recorder.rows, plan)

    def test_no_buoy_menu_and_strict_numeric_scoring(self):
        for split in ("dev", "test"):
            questions = SKILLS["buoy"][split]
            sheet, options = make_sheet("buoy", questions, "")
            self.assertNotIn("选项", sheet)
            self.assertNotIn("1.", sheet)
            self.assertTrue(all(len(o) == 99 and o[42] == "43" for o in options))
        self.assertEqual(parse_answers("[1,99,100,0,true]", [99] * 5), [1, 99, None, None, None])
        self.assertEqual(list(simple_bounds("buoy", questions).values()), [1, 4, 6])

    def test_pilot_never_sends_formal_holdout(self):
        model = NotebookModel()
        _, skills, diag = self.simulate(model, Plan(pilot=True))
        for _, sheet in model.calls:
            for q in SKILLS["tide"]["test"]:
                self.assertNotIn(question_text("tide", q), sheet)
        self.assertEqual(skills[0]["total"], 6)
        self.assertEqual(diag["tide"]["bounds"]["始终报同一答案"], 2)
        self.assertIsNone(diag["tide"]["pairs"][-1]["delta_rate"])
        self.assertIn("不适用", diag["tide"]["pairs"][-1]["notes"])

    def test_reordered_measurements_are_not_independent_questions(self):
        bank = {k: dict(v) for k, v in SKILLS.items()}
        ch, readings = bank["buoy"]["dev"][0]
        bank["buoy"]["test"] = ((ch, readings[::-1]),) + bank["buoy"]["test"][1:]
        with self.assertRaisesRegex(ValueError, "重复题"):
            validate_bank(bank)

    def test_paired_counts_and_missing_tokens(self):
        plan = Plan(budget=3, interval=1)
        study, skills, diag = self.simulate(OfflineSheet(), plan)
        for s in skills:
            pairs = diag[s["id"]]["pairs"]
            self.assertEqual(len(pairs), 12)
            for pair in pairs:
                self.assertEqual(pair["review_only"] - pair["basic_only"], pair["delta"])
                self.assertEqual(pair["review"] - pair["basic"], pair["delta"])
                self.assertEqual(pair["basic_calls"], 3 * pair["point"])
                self.assertEqual(pair["basic_all_calls"], 4 * pair["point"])
                self.assertEqual(pair["review_all_calls"], 4 * pair["point"])
                if pair["point"]:
                    self.assertIn("未触发", pair["notes"])
                    self.assertIsNone(pair["review_tokens"])
                else:
                    self.assertEqual(pair["review_tokens"], 0)
        page = report(self.folder, study, skills, dummy(), fixture=True).read_text(encoding="utf-8")
        payload = json.loads(
            page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        )
        self.assertEqual(payload["mode"], "协议自测")
        self.assertEqual(payload["diagnostics"], diag)
        with (self.folder / "留出分项.csv").open(encoding="utf-8-sig") as file:
            rows = list(csv.DictReader(file))
        edge = [r for r in rows if "边界" in r["分项"]]
        self.assertEqual(len(edge), 3 * (2 + 2 * len(plan.points)))
        self.assertTrue(all(r["题数"] == "4" for r in edge))

    def test_different_teacher_observations_are_flagged(self):
        class Noisy(NotebookModel):
            count = 0

            def answer(self, role, sheet, sizes):
                reply = super().answer(role, sheet, sizes)
                if role == "original":
                    self.count += 1
                    if self.count == 3:
                        reply.ids[0] = 2
                return reply

        _, skills, diag = self.simulate(Noisy(), Plan(pilot=True, interval=1))
        self.assertEqual(skills[0]["runs"][0]["teacher_disagreements"], 1)
        self.assertEqual([r["disagreements"] for r in diag["tide"]["pairs"]], [0, 1, 1])
        self.assertIn("教师答案不同", diag["tide"]["pairs"][-1]["notes"])
