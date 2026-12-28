"""桌面任务测试。仅使用临时目录和内存中的模拟服务。"""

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
from skillrebuild.model_config import TEMPLATE
from skillrebuild.quiz_model import Classroom, ModelError


class JobTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(jobs.run_lab, "ROOT", self.root))
        self.enterContext(patch.object(model_outputs, "OUTPUT", self.root / "模型结果"))
        self.events = []
        self.sent = []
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

    def test_offline(self):
        path, message = self.job("offline")
        self.assertTrue(path.is_file())
        self.assertEqual(len(list(path.parent.glob("*.csv"))), 3)
        self.assertIn("216", message)
        self.assertEqual(self.events[-1][:2], (2, 2))
        self.factory.assert_not_called()

    def test_cancel_before_save_and_reject_unknown_mode(self):
        with self.assertRaises(jobs.Cancelled):
            self.job("offline", budget=1, cancelled=lambda: len(self.events) >= 2)
        with self.assertRaises(ValueError):
            self.job("unknown")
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
        with self.assertRaises(jobs.Cancelled):
            self.job("pilot", cancelled=lambda: len(self.sent) >= 3)
        self.assertEqual(len(self.sent), 3)
        folder = next((self.root / "模型结果").iterdir())
        self.assertTrue((folder / "未完成.json").exists())
        with self.assertRaisesRegex(ValueError, "未完成批次"):
            self.job("pilot", resume=True, seed=119)
        self.assertEqual(len(self.sent), 3)
        self.events.clear()
        path, message = self.job("pilot", resume=True)
        self.assertEqual(path.parent, folder)
        self.assertTrue((folder / "实验参数.json").exists())
        self.assertNotIn("test-only-value", path.read_text(encoding="utf-8"))
        self.assertIn("复用 3 条", message)
        lines = (folder / "逐次调用.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), len(self.sent))
        self.assertEqual(self.events[-1][:2], (len(lines), 18))
        self.assertLessEqual(len(lines), 18)
        self.assertIn("留出评分", self.events[-1][2])
        self.events.clear()
        self.job("pilot", interval=1)
        self.assertEqual(self.events[0][:2], (0, 20))

    def test_resume_exact_batch(self):
        for limit in (2, 5):
            with self.assertRaises(jobs.Cancelled):
                self.job("pilot", cancelled=lambda: len(self.sent) >= limit)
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
        path, _ = self.job("full", budget=1)
        self.assertTrue(path.is_file())
        self.assertEqual(len(list(path.parent.glob("*.csv"))), 5)
        self.assertEqual(self.events[-1][:2], (len(self.sent), 270))
        self.assertLessEqual(len(self.sent), 270)


if __name__ == "__main__":
    unittest.main()
