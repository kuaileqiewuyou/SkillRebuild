"""只用自建海洋题库，复核离线实验的审计记录、统计口径和归档可重复性。"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from skillrebuild.classroom_bank import SKILLS
from skillrebuild.ocean_method import build_batch, replay_files
from skillrebuild.sea_tasks import baseline, describe, target
from skillrebuild.toy_rubrics import question_text


class OceanMethodTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch = build_batch(trials=3)

    def test_complete_matrix_and_repeatability(self):
        batch = self.batch
        self.assertEqual(batch["protocol"], "ocean-method-v1")
        self.assertEqual(set(batch["skills"]), set(SKILLS))
        self.assertEqual((batch["budget"], batch["trials"], batch["seed"]), (12, 3, 42))
        self.assertCountEqual(
            [(run["skill"], run["trial"]) for run in batch["runs"]],
            [(key, trial) for key in SKILLS for trial in (1, 2, 3)],
        )
        # 批次时间和编号可变，固定参数下实际证据、版本与答卷应能复算。
        self.assertEqual(build_batch(trials=3)["runs"], batch["runs"])

    def test_single_skill_and_budget_limits(self):
        for key in SKILLS:
            for cap, seed in ((1, 0), (5, 999999)):
                with self.subTest(skill=key, budget=cap):
                    batch = build_batch(skills=(key,), budget=cap, seed=seed)
                    self.assertEqual(batch["skills"], [key])
                    self.assertEqual((batch["budget"], batch["seed"], batch["trials"]), (cap, seed, 1))
                    [run] = batch["runs"]
                    self.assertEqual(run["skill"], key)
                    self.assertGreaterEqual(run["calls"], 1)
                    self.assertLessEqual(run["calls"], cap)
                    self.assertEqual(run["points"][-1]["calls"], run["calls"])
                    self.assertEqual(len(run["rows"]), 24)

    def test_reject_out_of_protocol_inputs(self):
        for argument, values in {
            "skills": [(), ("other",), ("flag", "flag")],
            "trials": [0, 2, 4],
            "seed": [-1, 1000000],
            "budget": [0, 13],
        }.items():
            for value in values:
                with self.subTest(argument=argument, value=value), self.assertRaises(ValueError):
                    build_batch(**{argument: value})

    def test_file_candidates_are_unique_and_replay_the_chosen_file(self):
        for run in self.batch["runs"]:
            calls = 0
            for event in run["events"]:
                self.assertEqual(event["calls"] - calls, int(bool(event["observed"])))
                if event["stage"] == 3:
                    versions = event["versions"]
                    self.assertEqual(len(versions), len(set(versions)))
                    self.assertEqual(versions[event["selected"]], run["files"][event["file"]])
                    if len(versions) == 1:
                        self.assertEqual(calls, event["calls"])
                calls = event["calls"]

    def test_all_runs_freeze_before_scoring(self):
        from skillrebuild.ocean_method import steps

        events = list(steps(trials=3))
        self.assertEqual([i for i, event in events if event["stage"] == 4], list(range(9)))
        self.assertTrue(all(e["stage"] < 5 for _, e in events[:-9]))
        self.assertTrue(all(e["stage"] == 5 for _, e in events[-9:]))
        self.assertEqual([i for i, _ in events[-9:]], list(range(9)))
        self.assertTrue(all("snapshot" in event for _, event in events[:-9]))

    def test_stage_order_budget_and_no_held_out_questions_in_development(self):
        for run in self.batch["runs"]:
            key = run["skill"]
            with self.subTest(skill=key, trial=run["trial"]):
                events = run["events"]
                stages = [event["stage"] for event in events]
                self.assertEqual(stages, sorted(stages))
                self.assertEqual(set(stages), {1, 2, 3, 4, 5})
                calls = [event["calls"] for event in events]
                self.assertEqual(calls, sorted(calls))
                self.assertTrue(0 <= calls[0] <= calls[-1] == run["calls"] <= self.batch["budget"])
                held_out = {row["question"] for row in run["rows"]}
                for event in events:
                    self.assertTrue(event["title"])
                    if event["stage"] < 5:
                        self.assertNotIn(event["question"], held_out)
                    if event["stage"] >= 4:
                        self.assertEqual(event["calls"], run["calls"])

    def test_full_held_out_sheet_and_reference_totals(self):
        for run in self.batch["runs"]:
            key = run["skill"]
            with self.subTest(skill=key, trial=run["trial"]):
                questions = SKILLS[key]["test"]
                lookup = {fmt(key, q): q for q in questions for fmt in (describe, question_text)}
                rows = run["rows"]
                self.assertCountEqual([lookup[r["question"]] for r in rows], questions)
                for row in rows:
                    q = lookup[row["question"]]
                    self.assertEqual(row["reference"], target(key, q))
                    self.assertEqual(row["plain"], baseline(key, q))
                    self.assertEqual(row["correct"], row["answer"] == row["reference"])
                for count, field in (("hits", "answer"), ("plain", "plain"), ("original", "original")):
                    self.assertEqual(run[count], sum(r[field] == r["reference"] for r in rows))

    def test_observed_points_and_first_threshold(self):
        for run in self.batch["runs"]:
            with self.subTest(skill=run["skill"], trial=run["trial"]):
                points = run["points"]
                self.assertEqual([p["calls"] for p in points], sorted(p["calls"] for p in points))
                self.assertEqual((points[0]["calls"], points[0]["hits"]), (0, run["plain"]))
                for key in ("calls", "hits", "rate"):
                    self.assertEqual(points[-1][key], run[key])
                gap = run["original"] - run["plain"]
                reached = []
                for point in points:
                    self.assertTrue(0 <= point["hits"] <= len(run["rows"]))
                    if gap <= 0:
                        self.assertIsNone(point["rate"])
                        continue
                    expected = (point["hits"] - run["plain"]) / gap
                    self.assertAlmostEqual(point["rate"], expected)
                    if expected >= 0.8:
                        reached.append(point["calls"])
                self.assertEqual(run["first80"], reached[0] if reached else None)

    def test_file_round_trip_reproduces_frozen_answers(self):
        for run in self.batch["runs"]:
            with self.subTest(skill=run["skill"], trial=run["trial"]):
                files = json.loads(json.dumps(run["files"], ensure_ascii=False))
                self.assertEqual(set(files), {"SKILL.md", "rules.json"})
                self.assertTrue(files["SKILL.md"].strip())
                self.assertIsInstance(json.loads(files["rules.json"]), dict)
                self.assertEqual(replay_files(run["skill"], files), [r["answer"] for r in run["rows"]])


if __name__ == "__main__":
    unittest.main()
