"""在隔离的临时目录里调用离线命令行入口，不触碰已有实验数据。"""

import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run_ocean


class OceanCliTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.archive = self.root / "复现实验"

    def invoke(self, *args, status=0):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            try:
                code = run_ocean.main(list(args), root=self.root)
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, status, output.getvalue())
        return output.getvalue()

    def create(self, *args):
        text = self.invoke(*args)
        [batch] = self.archive.iterdir()
        self.assertIn(batch.name, text)
        return batch

    def test_default_and_read_only_verification(self):
        folder = self.create()
        data = json.loads((folder / "批次.json").read_text(encoding="utf-8"))
        self.assertEqual(data["skills"], ["tide", "flag", "buoy"])
        self.assertEqual(len(data["runs"]), 3)

        def manifest():
            return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.root.rglob("*") if p.is_file()}

        before = manifest()
        self.assertIn("复核通过", self.invoke("--verify", folder.name))
        self.assertEqual(manifest(), before)

    def test_filtered_run_and_detect_missing_or_changed_export(self):
        folder = self.create("--skill", "buoy", "--trials", "3", "--budget", "5", "--seed", "99")
        data = json.loads((folder / "批次.json").read_text(encoding="utf-8"))
        self.assertEqual((data["skills"], data["trials"], data["budget"], data["seed"]), (["buoy"], 3, 5, 99))
        self.invoke("--verify", folder.name)
        for path in (folder / "skills" / "buoy" / "trial-03" / "rules.json", folder / "留出明细.csv"):
            with self.subTest(file=path.name):
                original = path.read_bytes()
                path.write_bytes(b"corrupt")
                self.assertIn(path.name, self.invoke("--verify", folder.name, status=1))
                path.unlink()
                self.assertIn(path.name, self.invoke("--verify", folder.name, status=1))
                path.write_bytes(original)

    def test_changed_answer_and_wrong_bank_are_rejected(self):
        folder = self.create("--skill", "tide")
        path = folder / "批次.json"
        original = path.read_text(encoding="utf-8")
        for field, message in (("answer", "批次记录与重新演算不一致"), ("bank_sha256", "题库摘要不同")):
            data = json.loads(original)
            if field == "answer":
                data["runs"][0]["rows"][0]["answer"] = "改动过的答案"
            else:
                data[field] = "other-bank"
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            self.assertIn(message, self.invoke("--verify", folder.name, status=1))

    def test_invalid_requests_do_not_create_an_archive(self):
        for option, value in (("--skill", "unknown"), ("--budget", "13"), ("--trials", "2")):
            self.invoke(option, value, status=2)
        self.invoke("--verify", "bad", "--seed", "42", status=2)
        self.invoke("--seed", "-1", status=1)
        self.invoke("--verify", "../bad", status=1)
        self.invoke("--verify", "missing", status=1)
        self.assertFalse(self.archive.exists())


if __name__ == "__main__":
    unittest.main()
