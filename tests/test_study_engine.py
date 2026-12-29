"""用封闭的假客户端检查调用预算、模型隔离、逐文件验证、评测时序和停止路径。"""

import json
import sys
import unittest
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from skillrebuild import study, study_archive, study_run
from skillrebuild.study_input import load_task
from skillrebuild.study_models import StudyModelError


class FakeClient:
    """只为临时自建题库产生可预测答卷，绝不接触真实服务。"""

    def __init__(self, *, tie=False):
        self.calls = []
        self.schemas = []
        self.drafts = 0
        self.comparisons = 0
        self.tie = tie

    def complete(self, role, system, message, *, schema=None):
        self.calls.append((role, system, message))
        self.schemas.append(schema)
        if role == "target":
            text = '{"value":"public-output","count":1}'
        elif role == "builder":
            if system.startswith(study.ANSWER):
                self.comparisons += 1
                is_b = self.comparisons % 2 == 0
                text = '{"value":"public-output","count":1}' if is_b or self.tie else '{"count":1}'
            else:
                self.drafts += 1
                text = f"候选说明 #{self.drafts}"
                if schema is not None:
                    text = json.dumps({"处理步骤": text, "映射与边界": "字段约定"}, ensure_ascii=False)
        elif role == "evaluator":
            text = "{}"
            if "ORIGINAL-INSTRUCTIONS" in system:
                text = '{"value":"scoring-label","count":1}'
            elif "候选说明" in system:
                text = (
                    '{"value":"scoring-label","count":1}' if message == "HOLDOUT-A" else '{"value":"X","count":1}'
                )
        else:
            raise AssertionError(role)
        return {
            "text": text,
            "prompt_tokens": 10,
            "completion_tokens": 2,
            "total_tokens": 12,
            "reasoning_content": "private-metadata",
            "model": "fake",
        }


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        folder = self.root / "自建样例"
        (folder / "references").mkdir(parents=True)
        (folder / study.MAIN).write_text("ORIGINAL-INSTRUCTIONS", encoding="utf8")
        (folder / study.REF).write_text("PRIVATE-TABLE", encoding="utf8")
        spec = {
            "title": "记录转换",
            "brief": "输出 value 和 count",
            "dev": [f"DEVELOP-{i:02d}" for i in range(96)],
            "test": [
                {"question": q, "expected": {"value": "scoring-label", "count": 1}}
                for q in ("HOLDOUT-A", "HOLDOUT-B")
            ],
        }
        (folder / "benchmark.json").write_text(json.dumps(spec), encoding="utf8")
        self.task = load_task("custom", folder)
        self.roles = dict.fromkeys(study.ROLES, "fake")
        self.prices = {"fake": {"input": 2, "output": 5}}

    def experiment(self, budget=6, repeats=1, client=None, **options):
        batch = study.plan(self.task, budget, repeats, 42, self.roles)
        return study.Experiment(self.task, batch, client or FakeClient(), self.roles, self.prices, **options)

    def test_only_public_output_reaches_builder_and_no_holdout_before_sealing(self):
        client = FakeClient()
        engine = self.experiment(repeats=2, client=client)
        observed = []

        def require_sealed():
            trials = engine.batch["trials"]
            self.assertEqual(len(trials), 2)
            for trial in trials:
                self.assertEqual(len(trial["checkpoints"]), 3)
                self.assertEqual(trial["digest"], trial["checkpoints"][-1]["digest"])
            observed.append(len(client.calls))
            return ["HOLDOUT-A", "HOLDOUT-B"]

        with patch.object(type(self.task), "test", side_effect=require_sealed):
            result = engine.run()
        self.assertEqual(result["status"], "completed")
        self.assertTrue(observed)
        self.assertEqual([t["seed"] for t in result["trials"]], [42, 43])
        dev_prompts = []
        evaluator_started = False
        for role, system, message in client.calls:
            content = system + message
            self.assertNotIn("scoring-label", content)
            self.assertNotIn("private-metadata", content)
            if role == "evaluator":
                evaluator_started = True
                self.assertIn(message, self.task.test())
            else:
                self.assertFalse(evaluator_started)
                self.assertNotIn("HOLDOUT-", content)
            if role == "target":
                self.assertIn("ORIGINAL-INSTRUCTIONS", system)
                self.assertIn("PRIVATE-TABLE", system)
                self.assertTrue(message.startswith("DEVELOP-"))
            elif role == "builder":
                self.assertNotIn("ORIGINAL-INSTRUCTIONS", content)
                self.assertNotIn("PRIVATE-TABLE", content)
                dev_prompts.append(content)
        self.assertIn("public-output", "".join(dev_prompts))
        self.assertNotIn("private-metadata", json.dumps(result))

    def test_one_file_at_a_time_and_selected_checkpoint(self):
        for tie in (False, True):
            with self.subTest(tie=tie):
                result = self.experiment(client=FakeClient(tie=tie)).run()
                (trial,) = result["trials"]
                points = trial["checkpoints"]
                self.assertEqual([p["calls"] for p in points], [4, 5, 6])
                self.assertEqual(len(trial["comparisons"]), 3)
                for index, comparison in enumerate(trial["comparisons"]):
                    first, second = comparison["candidates"]
                    self.assertEqual(comparison["selected"], 0 if tie else 1)
                    self.assertEqual(points[index]["files"], comparison["candidates"][comparison["selected"]])
                    if index > 0:
                        self.assertEqual(points[index - 1]["files"], first)
                        changed = {k for k in first if first[k] != second[k]}
                        self.assertEqual(changed, {study.REF if index == 1 else study.MAIN})
                self.assertEqual(trial["files"], points[-1]["files"])
                self.assertEqual([row["rebuilt"] for row in trial["rows"]], points[-1]["answers"])
                self.assertEqual(result["summary"]["nsr"], 0.5)
                self.assertEqual(result["summary"]["nu"], 0.75)

    def test_schedule_matches_every_request_and_counts_target_questions_once(self):
        for budget in (6, 7, 11, 12, 14, 95, 96):
            with self.subTest(budget=budget):
                engine = self.experiment(budget=budget, repeats=2)
                result = engine.run()
                self.assertEqual(result["status"], "completed")
                counts = Counter(role for role, _, _ in engine.client.calls)
                self.assertEqual(counts, result["expected"])
                self.assertEqual(counts["target"], budget * 2)
                self.assertEqual(counts["evaluator"], self.task.test_count * 5 * 2)
                self.assertAlmostEqual(result["cost"], len(engine.client.calls) * 30 / 1_000_000)
                queries = [q for role, _, q in engine.client.calls if role == "target"]
                for i, trial in enumerate(result["trials"]):
                    self.assertEqual(trial["target_calls"], budget)
                    self.assertEqual(
                        queries[i * budget : (i + 1) * budget], self.task.dev(trial["seed"])[:budget]
                    )

    def test_invalid_schedule_rejected_before_launch(self):
        for budget, repeats, seed in ((5, 1, 0), (97, 1, 0), (6, 0, 0), (6, 6, 0), (6, 1, -1), (6, True, 0)):
            with self.assertRaises(ValueError):
                study.plan(self.task, budget, repeats, seed, self.roles)

    def test_checkpoint_stop_never_publishes_partial_scores(self):
        client = FakeClient()

        def checkpoint():
            if any(role == "evaluator" for role, _, _ in client.calls):
                raise study.Stopped()

        batch = self.experiment(client=client, checkpoint=checkpoint).run()
        self.assertEqual(batch["status"], "stopped")
        self.assertEqual(batch["summary"], {})
        self.assertEqual(sum(row["role"] == "evaluator" for row in batch["usage"]), 1)
        self.assertEqual(batch["trials"][0]["rows"], [])

    def test_no_positive_reference_gap(self):
        def row(plain, rebuilt, original):
            return {
                key: {"checks": {"a": a, "b": b}}
                for key, (a, b) in zip(study.ARMS, (plain, rebuilt, original), strict=True)
            }

        for original in ((True, False), (False, False)):
            summary = study.summarize([row((True, False), (True, True), original)])
            self.assertIsNone(summary["nsr"])
            self.assertIsNone(summary["nu"])
        summary = study.summarize([row((False, False), (True, True), (True, False))])
        self.assertIsNone(summary["nsr"])
        self.assertEqual(summary["nu"], 2.0)

    def test_agreement_handles_null_duplicates_and_boolean_values(self):
        self.assertEqual(study._matches('{"x":null}', '{"x":null}'), 1)
        self.assertEqual(study._matches('{"x":null}', "{}"), 0)
        self.assertEqual(study._matches('{"x":1}', '{"x":true}'), 0)
        self.assertEqual(study._matches('{"x":1}', '{"x":0,"x":1}'), 0)
        self.assertEqual(study._matches('{"x":1}', "not JSON"), 0)

    def test_local_schema_only_constrains_public_answer_fields(self):
        task = load_task("clean")
        batch = study.plan(task, 6, 1, 42, self.roles)
        batch["on_device"] = list(study.ROLES)
        client = FakeClient()
        result = study.Experiment(task, batch, client, self.roles, {}).run()
        self.assertEqual(result["status"], "completed")
        for (_, system, _), schema in zip(client.calls, client.schemas, strict=True):
            if system.startswith(study.ANSWER):
                self.assertEqual(set(schema["required"]), {"货号", "库位", "数量", "状态"})
                self.assertEqual(schema["properties"]["数量"], {"type": "integer"})
                self.assertNotIn("D2", json.dumps(schema))
            else:
                self.assertEqual(set(schema["required"]), {"处理步骤", "映射与边界"})
                self.assertNotIn("D2", json.dumps(schema))
        self.assertEqual(study.public_schema("custom"), {"type": "object"})

    def test_unexpected_service_errors_are_not_copied_to_disk(self):
        with patch.object(study_run.study_local, "local_profile", side_effect=RuntimeError("private-message")):
            result = study_run.run(
                self.root, self.task, 6, 1, 42, {}, dict.fromkeys(study.ROLES, study_run.LOCAL)
            )
        self.assertEqual(result["status"], "failed")
        self.assertNotIn("private-message", json.dumps(study_archive.load(self.root, result["id"])))

    def test_runner_uses_only_active_profiles_and_omits_secrets(self):
        client = FakeClient()
        bindings = {**self.roles, "target": study_run.LOCAL}
        profiles = {
            "fake": {
                "model": "remote-mock",
                "base_url": "https://example.invalid/v1",
                "key_env": "EXAMPLE_KEY",
            },
            "unused": {"model": "unused-entry"},
        }
        with (
            patch.object(study_run, "StudyModels", return_value=nullcontext(client)) as factory,
            patch.object(
                study_run.study_local, "local_profile", return_value=nullcontext({"model": "local"})
            ) as host,
        ):
            result = study_run.run(
                self.root, self.task, 6, 1, 42, profiles, bindings, secrets={"EXAMPLE_KEY": "test-secret"}
            )
        host.assert_called_once_with(self.root)
        self.assertNotIn("unused", factory.call_args.args[0]["models"])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["on_device"], ["target"])
        self.assertEqual(study_archive.load(self.root, result["id"]), result)
        for path in (self.root / "技能实验").rglob("*"):
            if path.is_file():
                self.assertNotIn(b"test-secret", path.read_bytes())

    def test_runner_cancel_before_loading_local_service(self):
        def stop():
            raise study.Stopped()

        with (
            patch.object(study_run.study_local, "local_profile") as host,
            patch.object(study_run, "StudyModels") as factory,
        ):
            result = study_run.run(
                self.root,
                self.task,
                6,
                1,
                42,
                {},
                dict.fromkeys(study.ROLES, study_run.LOCAL),
                checkpoint=stop,
            )
        host.assert_not_called()
        factory.assert_not_called()
        self.assertEqual(result["status"], "stopped")
        self.assertFalse(result["usage"])
        self.assertEqual(study_archive.load(self.root, result["id"]), result)

    def test_model_error_is_archived_without_final_score(self):
        client = FakeClient()
        with (
            patch.object(study_run, "StudyModels", return_value=nullcontext(client)),
            patch.object(client, "complete", side_effect=StudyModelError("模型请求失败")),
            patch.object(study_run.study_local, "local_profile") as host,
        ):
            result = study_run.run(self.root, self.task, 6, 1, 42, {"fake": {"model": "fake"}}, self.roles)
        host.assert_not_called()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["summary"], {})
        self.assertEqual(study_archive.load(self.root, result["id"]), result)
