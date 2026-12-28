"""核对现有模型报告到腾讯文档追加行的转换。所有样本仅在临时目录使用。"""
import csv
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.test_models import OfflineSheet, dummy, Plan, Study, Recorder
from skillrebuild import model_outputs
from tools.export_records import export, safe


class ExportTests(unittest.TestCase):
    def test_pilot_and_self_test(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp, patch.object(model_outputs, "OUTPUT", Path(tmp)):
            conf, plan = dummy(), Plan(pilot=True)
            for self_test in (True, False):
                folder = model_outputs.begin(plan, conf)
                rec = Recorder(OfflineSheet(), folder, plan.upper, quiet=True)
                study = Study(plan, rec)
                model_outputs.report(folder, study, study.run(), conf, fixture=self_test)
                if self_test:
                    with self.assertRaisesRegex(ValueError, "拒收"):
                        export(folder, "P001")
                    continue
                with redirect_stdout(StringIO()):
                    export(folder, "P001")
                files = sorted((folder / "表格追加_P001").glob("*.tsv"))
                self.assertEqual(len(files), 3)
                for file, count, width in zip(files, [1, 2, 7], [14, 13, 8]):
                    with file.open(encoding="utf-8-sig", newline="") as src:
                        rows = list(csv.reader(src, delimiter="\t"))
                    self.assertEqual(len(rows), count)
                    self.assertTrue(all(row[0] == "P001" and len(row) == width for row in rows))
                    if width == 8:
                        self.assertTrue(all(r[4:7] == ["", "", ""] for r in rows))
                        self.assertEqual(sum(int(r[3]) for r in rows), rec.pos)
                with self.assertRaisesRegex(ValueError, "覆盖"):
                    export(folder, "P001")

    def test_reject_unsafe_text(self):
        for text in ("=2+3", " +1", "@test", "＝1", "a\tb"):
            with self.assertRaises(ValueError):
                safe(text)
        with self.assertRaises(ValueError):
            export(ROOT, "../M001")
