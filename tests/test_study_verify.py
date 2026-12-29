"""只在临时目录复核合成的批次。"""

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from skillrebuild.study import ANSWER, ROLES, Experiment, plan
from skillrebuild.study_archive import save
from skillrebuild.study_input import load_task
from skillrebuild.study_verify import verify


class FakeClient:
    def complete(self, role, system, user):
        if role == "builder" and not system.startswith(ANSWER):
            return {"text": "按步骤整理登记数量。", "model": "local-test"}
        return {"text": '{"数量": 5}', "model": "local-test"}


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        task = load_task("clean")
        names = dict.fromkeys(ROLES, "fake")
        batch = plan(task, 7, 2, 42, names)
        self.batch = Experiment(task, batch, FakeClient(), names, {}).run()
        self.ref = self.batch["id"]
        self.base = save(self.root, self.batch)
        self.data = self.base / "批次.json"

    def test_read_only(self):
        before = self.data.read_bytes()
        with patch("skillrebuild.study_models.StudyModels.complete", side_effect=AssertionError):
            self.assertIn("复核通过", verify(self.root, self.ref))
        self.assertEqual(before, self.data.read_bytes())

    def test_changed_file(self):
        (self.base / "第2次" / "references" / "规则.md").write_text("已改动", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "封存文件"):
            verify(self.root, self.ref)

    def test_same_files_v14_and_legacy(self):
        batch = deepcopy(self.batch)
        comparison = batch["trials"][0]["comparisons"][0]
        self.assertEqual(*comparison["candidates"])
        # 两次测量用同样的候选文件，B 的回答碰巧匹配了一个字段。
        comparison["evidence"][0]["answers"][0] = "{}"
        comparison["scores"] = [0, 1]
        for version, selected in (("1.4", 0), (None, 1)):
            if version is None:
                batch.pop("method_version", None)
            else:
                batch["method_version"] = version
            comparison["selected"] = selected
            self.data.write_text(json.dumps(batch), encoding="utf-8")
            self.assertIn("复核通过", verify(self.root, self.ref))
            comparison["selected"] = 1 - selected
            self.data.write_text(json.dumps(batch), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "采用结果"):
                verify(self.root, self.ref)

    def test_bad_record(self):
        def tamper(fields, value):
            batch = deepcopy(self.batch)
            item = batch
            for key in fields[:-1]:
                item = item[key]
            item[fields[-1]] = value
            self.data.write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                verify(self.root, self.ref)

        tamper(["fingerprint"], "不一致")
        tamper(["status"], "stopped")
        tamper(["usage"], [])
        seal = next(i for i, e in enumerate(self.batch["events"]) if e["stage"] == 3)
        compared = next(i for i, e in enumerate(self.batch["events"]) if e["title"].startswith("复核 "))
        for event in (seal, compared):
            tamper(["events", event, "trial"], 2)
            tamper(["events", event, "calls"], 0)
            tamper(["events", event, "files"], {})
            tamper(["events"], self.batch["events"][:event] + self.batch["events"][event + 1 :])
        tamper(["summary", "rebuilt", "u"], 0.321)
        tamper(["trials", 0, "points", 1, "sr"], 0.8)
        tamper(["trials", 0, "comparisons", 1, "candidates", 1, "SKILL.md"], "连带修改")
        tamper(["trials", 1, "checkpoints", 1, "digest"], "伪造")
        tamper(["trials", 1, "checkpoints", 0, "answers", 0, "checks"], {"结果": True})
        tamper(["trials", 1, "rows", 0, "plain", "checks"], {"伪造": True})
