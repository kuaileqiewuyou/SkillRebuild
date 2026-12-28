"""用 python -B -m unittest -v 复核本地演示的实验设计和导出结果。"""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from skillrebuild import run_lab
from skillrebuild import experiment as exp


class TestLab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        observed = []
        local_target = exp.target

        def count(skill, q):
            observed.append((skill, q))
            return local_target(skill, q)

        with patch.object(exp, "target", count):
            cls.results = exp.run_experiment()
        cls.observed = observed

    def test_holdout_used_after_development(self):
        split = self.results["development_calls"]
        self.assertEqual(split, 216)
        self.assertEqual(self.results["evaluation_calls"], 72)
        for skill, q in self.observed[:split]:
            self.assertIn(q, exp.SKILLS[skill]["dev"])
            self.assertNotIn(q, exp.SKILLS[skill]["test"])
        self.assertCountEqual(self.observed[split:], [
            (skill, q) for skill, cfg in exp.SKILLS.items() for q in cfg["test"]
        ])

    def test_paired_orders_and_snapshots(self):
        for skill in self.results["skills"]:
            for basic, review in skill["trials"]:
                self.assertEqual([s.get("question") for s in basic["steps"]],
                                 [s.get("question") for s in review["steps"]])
                self.assertEqual(review["lost"], 0)
                for run in (basic, review):
                    steps = run["steps"]
                    self.assertEqual([s["calls"] for s in steps], list(range(13)))
                    self.assertEqual(steps[0]["hits"], skill["base"])
                    for n, s in enumerate(steps):
                        self.assertEqual(len(s["answers"]), 24)
                        hits = sum(v == q["target"] for v, q in zip(s["answers"], skill["tests"]))
                        self.assertEqual(hits, s["hits"])
                        self.assertAlmostEqual(s["rate"], (hits - skill["base"]) / (24 - skill["base"]))
                        if s.get("decision") == "撤回":
                            self.assertEqual(s["answers"], steps[n-1]["answers"])
                            self.assertGreater(s["avoided"], 0)
                    first = next((s["calls"] for s in steps if s["rate"] >= 0.8), None)
                    self.assertEqual(first, run["first80"])

    def test_metric_and_budget_limits(self):
        self.assertAlmostEqual(exp.relative_recovery(22, 11, 24), 11/13)
        self.assertEqual(exp.relative_recovery(10, 11, 24), -1/13)
        self.assertIsNone(exp.relative_recovery(12, 12, 12))
        for invalid in (0, 13):
            with self.assertRaises(ValueError):
                exp.run_experiment(budget=invalid)
        short = exp.run_experiment(budget=1)
        self.assertEqual(short["development_calls"], 18)
        for a, b in zip(short["skills"], self.results["skills"]):
            for trial, full in zip(a["trials"], b["trials"]):
                for run, original in zip(trial, full):
                    self.assertEqual(run["steps"], original["steps"][:2])

    def test_files(self):
        with TemporaryDirectory(dir=run_lab.ROOT) as tmp:
            report = run_lab.save_report(self.results, Path(tmp))
            self.assertNotIn("__RESULTS__", report.read_text(encoding="utf-8"))
            for name, rows in (("汇总", 18), ("逐轮记录", 234), ("留出题明细", 5616)):
                with (report.parent / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
                    self.assertEqual(sum(1 for _ in csv.DictReader(f)), rows)


if __name__ == "__main__":
    unittest.main()
