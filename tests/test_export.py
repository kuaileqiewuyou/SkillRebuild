"""核对现有模型报告到腾讯文档追加行的转换。所有样本仅在临时目录使用。"""
import csv
from contextlib import redirect_stdout
from io import StringIO
import json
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
    def pilot(self, self_test=False, plan=None):
        conf, plan = dummy(), plan or Plan(pilot=True)
        folder = model_outputs.begin(plan, conf)
        rec = Recorder(OfflineSheet(), folder, plan.upper, quiet=True)
        study = Study(plan, rec)
        skills = study.run()
        if not self_test:
            # 仅在临时目录覆盖正常服务回报的导出分支。
            for row in rec.rows:
                row["returned_model"] = "example-local"
        model_outputs.report(folder, study, skills, conf, fixture=self_test)
        return folder, rec.pos

    def test_pilot_and_self_test(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp, patch.object(model_outputs, "OUTPUT", Path(tmp)):
            for self_test in (True, False):
                folder, calls = self.pilot(self_test)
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
                    if width == 14:
                        self.assertEqual(rows[0][5:7], ["服务默认", "服务默认"])
                    if width == 8:
                        self.assertTrue(all(r[4:7] == ["", "", ""] for r in rows))
                        self.assertEqual(sum(int(r[3]) for r in rows), calls)
                with self.assertRaisesRegex(ValueError, "覆盖"):
                    export(folder, "P001")

    def test_one_skill_scope_in_history_report_and_export(self):
        from desktop import history
        with tempfile.TemporaryDirectory() as temp, patch.object(model_outputs, "OUTPUT", Path(temp)/"模型结果"):
            with self.assertRaises(ValueError):
                Plan(pilot=True, only_skill="flag")
            with self.assertRaises(ValueError):
                Plan(only_skill="unknown")
            plan = Plan(budget=2, only_skill="buoy")
            folder, _ = self.pilot(plan=plan)
            batch, = history.scan(Path(temp))
            self.assertEqual((batch.only_skill, batch.title), ("buoy", "单项实验"))
            self.assertEqual(list(history.curves(batch)), ["浮标统计"])
            with redirect_stdout(StringIO()):
                export(folder, "ONE")
            files = sorted((folder / "表格追加_ONE").glob("*.tsv"))
            self.assertEqual(len(files), 3)
            rows = [f.read_text(encoding="utf-8-sig").splitlines() for f in files]
            self.assertEqual([len(r) for r in rows], [1, 6, 7])
            self.assertEqual(rows[0][0].split("\t")[3], "浮标统计")
            self.assertTrue(all(r.split("\t")[1] == "浮标统计" for r in rows[1]))
            self.assertNotIn("only_skill", model_outputs._plan_data(Plan()))
            self.assertNotIn("only_skill", model_outputs._plan_data(Plan(pilot=True)))

    def test_legacy_parameters_keep_explicit_values(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp, patch.object(model_outputs, "OUTPUT", Path(tmp)):
            # 模拟旧版，HTML 和参数文件都没有顶层标记。
            with patch.object(model_outputs, "REQUEST_SETTINGS", {}):
                folder, _ = self.pilot()
            path = folder / "实验参数.json"
            params = json.loads(path.read_text(encoding="utf-8"))
            with self.assertRaisesRegex(ValueError, "参数不完整"):
                export(folder, "MISSING")
            params["generation_parameters"] = "service_default"
            path.write_text(json.dumps(params), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "标记不符"):
                export(folder, "ONLYCONFIG")
            del params["generation_parameters"]
            for agent in params["agents"].values():
                agent.update(temperature=0.2, max_tokens=1024, timeout=120)
            path.write_text(json.dumps(params), encoding="utf-8")
            with redirect_stdout(StringIO()):
                export(folder, "OLD")
            with (folder / "表格追加_OLD" / "01实验配置.tsv").open(encoding="utf-8-sig", newline="") as src:
                row = next(csv.reader(src, delimiter="\t"))
            self.assertEqual(row[5:7], ["0.2", "1024"])

    def test_refuse_ambiguous_generation_parameters(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp, patch.object(model_outputs, "OUTPUT", Path(tmp)):
            folder, _ = self.pilot()
            path = folder / "实验参数.json"
            params = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(params.pop("generation_parameters"), "service_default")
            cases = (
                (None, {}),
                ("unknown", {}),
                ("service_default", {"temperature": 0.1}),
                ("service_default", {"max_tokens": 1024}),
            )
            for marker, extra in cases:
                with self.subTest(marker=marker, extra=extra):
                    record = params if marker is None else dict(params, generation_parameters=marker)
                    with patch.dict(params["agents"]["review"], extra):
                        path.write_text(json.dumps(record), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "参数"):
                        export(folder, "BAD")
                    self.assertFalse((folder / "表格追加_BAD").exists())

    def test_reject_unsafe_text(self):
        for text in ("=2+3", " +1", "@test", "＝1", "a\tb"):
            with self.assertRaises(ValueError):
                safe(text)
        with self.assertRaises(ValueError):
            export(ROOT, "../M001")
