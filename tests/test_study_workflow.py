"""Exercise the new workflow with local test doubles, including deliberately inconsistent actions."""

import csv
import json
import sys
import unittest
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from skillrebuild import fulfillment, study, study_archive, study_run
from skillrebuild.study_input import load_task
from skillrebuild.study_verify import verify
from skillrebuild.study_workflow import arm_order
from tests.test_study_engine import FakeClient


class TwoStepClient(FakeClient):
    def complete(self, role, system, message, *, schema=None):
        if role != "evaluator":
            return super().complete(role, system, message, schema=schema)
        self.calls.append((role, system, message))
        original = "name: fulfillment" in system
        if fulfillment.ACTION_BRIEF in system:
            question = message.splitlines()[0]
            answer = fulfillment.oracle_action(question) if original else {}
        else:
            question = message.splitlines()[1]
            answer = fulfillment.oracle_final(question) if "候选说明" in system else {}
        return {"text": json.dumps(answer, ensure_ascii=False), "total_tokens": 42}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.task = load_task("fulfillment")
        self.client = TwoStepClient()
        self.roles = dict.fromkeys(study.ROLES, "test")

    def execute(self, budget=8, repeats=1, ev=2, **options):
        with patch.object(study_run, "StudyModels", return_value=nullcontext(self.client)):
            return study_run.run(
                self.root,
                self.task,
                budget,
                repeats,
                42,
                {"test": {"model": "test"}},
                self.roles,
                eval_repeats=ev,
                **options,
            )

    def test_every_budget_has_room_for_all_three_files(self):
        for budget in range(6, 97):
            setup = study.allocation(budget)
            steps = [setup["infer"], setup["select"], *setup["refine"]]
            self.assertTrue(all(s > 0 for s in steps))
            self.assertEqual(sum(steps), budget)
        for invalid in [0, True, 1.0, 8]:
            with self.assertRaises(ValueError):
                study.plan(self.task, 96, 1, 0, self.roles, invalid)
        with self.assertRaises(ValueError):
            study.plan(load_task("clean"), 8, 1, 0, self.roles, 2)
        for index in range(1, 26):
            self.assertEqual({arm_order(42, r, index)[0] for r in range(1, 4)}, set(study.ARMS))

    def test_96_budget_multiple_builds_and_sealed_evaluation(self):
        events = []
        b = self.execute(96, 3, 3, emit=events.append)
        self.assertEqual(b["status"], "completed")
        self.assertEqual(b["expected"], {"target": 288, "builder": 486, "evaluator": 1350})
        self.assertEqual(len(b["usage"]), 2124)
        self.assertEqual([t["seed"] for t in b["trials"]], [42, 43, 44])
        self.assertEqual([t["target_calls"] for t in b["trials"]], [96] * 3)
        self.assertEqual([e["requests"] for e in events if e.get("stage") == 3], [258, 516, 774])
        self.assertEqual([len(c["candidates"]) for c in b["trials"][0]["comparisons"]], [6, 3, 3, 3])
        self.assertEqual([p["calls"] for p in b["trials"][0]["checkpoints"]], [76, 83, 90, 96])
        self.assertEqual({len(t["rows"]) for t in b["trials"]}, {75})
        self.assertEqual(b["summary"]["rebuilt"], {"sr": 1.0, "u": 0.0})
        self.assertEqual(b["summary"]["original"], {"sr": 0.0, "u": 1.0})
        self.assertIsNone(b["summary"]["nsr"])
        self.assertEqual(b["summary"]["nu"], 0.0)
        self.assertEqual(b["intervals"]["sr"], [1, 1])
        self.assertEqual(len(b["by_task"]), 5)
        self.assertIn("复核通过", verify(self.root, b["id"]))
        folder = self.root / "技能实验" / b["id"]
        for name, n in (("任务得分", 15), ("行为明细", 675), ("逐题明细", 675), ("调用记录", 2124)):
            with (folder / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
                self.assertEqual(len(list(csv.reader(f))), n + 1)

    def test_output_only_and_no_grading_feedback(self):
        b = self.execute()
        self.assertEqual(Counter(r for r, _, _ in self.client.calls), b["expected"])
        self.assertEqual(len(self.client.calls), 324)
        for i, (role, system, message) in enumerate(self.client.calls):
            if i < 24:
                self.assertNotEqual(role, "evaluator")
                self.assertFalse(any(q in message or q in system for q in self.task.test()))
                if role == "builder":
                    self.assertNotIn("name: fulfillment", system + message)
                    self.assertNotIn("冷藏品只有西仓可出库", system + message)
            else:
                self.assertEqual(role, "evaluator")
                if i % 2 == 0:
                    self.assertIn(fulfillment.ACTION_BRIEF, system)
                else:
                    self.assertIn("库存流水", message)
                    self.assertNotIn("就近出库", message)
                    self.assertNotIn("checks", message)
        self.assertTrue(all(r["repeat"] in (1, 2) for r in b["trials"][0]["rows"]))

    def test_archive_does_not_trust_behavior_or_aggregate_fields(self):
        batch = self.execute()
        path = self.root / "技能实验" / batch["id"] / "批次.json"
        source = path.read_text(encoding="utf8")
        for key in (
            "action",
            "state",
            "behavior",
            "category",
            "repeat",
            "scores",
            "usage",
            "interval",
            "file",
            "seal",
        ):
            with self.subTest(field=key):
                b = json.loads(source)
                t = b["trials"][0]
                row = t["rows"][0]
                answer = row["original"]
                if key == "action":
                    answer["action"] = "{}"
                elif key == "state":
                    answer["state"] = {}
                elif key == "behavior":
                    answer["behavior"]["运输选择"] = False
                elif key == "category":
                    row["category"] = "冷链受限"
                elif key == "repeat":
                    row["repeat"] = 2
                elif key == "scores":
                    b["by_task"][row["category"]]["rebuilt"]["sr"] = 0.5
                elif key == "usage":
                    b["usage"].reverse()
                elif key == "interval":
                    b["intervals"]["sr"] = [0, 0]
                elif key == "file":
                    t["comparisons"][1]["candidates"][1]["SKILL.md"] = "other"
                else:
                    next(e for e in b["events"] if e["stage"] == 3)["requests"] += 1
                path.write_text(json.dumps(b, ensure_ascii=False), encoding="utf8")
                with self.assertRaises(ValueError):
                    verify(self.root, b["id"])

    def test_partial_run_never_publishes_metrics(self):
        def cancel():
            if len(self.client.calls) >= 31:
                raise study.Stopped()

        b = self.execute(checkpoint=cancel)
        self.assertEqual(b["status"], "stopped")
        self.assertEqual(study_archive.load(self.root, b["id"])["summary"], {})
        self.assertEqual(len(b["trials"][0]["rows"]), 1)
        with self.assertRaises(ValueError):
            verify(self.root, b["id"])
