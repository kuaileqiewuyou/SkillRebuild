"""归档测试只读写临时目录。"""

import csv
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from skillrebuild import study_archive as archive


def sample(i=1):
    return {
        "protocol": "study-v1",
        "id": f"20261229_1700{i:02d}_000000",
        "started": f"2026-12-29 17:00:{i:02d}",
        "task": "clean",
        "title": "数据清洗<script>",
        "budget": 12,
        "seed": 42,
        "repeats": 1,
        "status": "completed",
        "models": {"target": "目标", "builder": "重建", "evaluator": "评测"},
        "trials": [
            {
                "seed": 42,
                "target_calls": 9,
                "files": {"SKILL.md": "# 说明\n\n读取规则文件。", "references/规则.md": "# 自建规则\n"},
                "rows": [
                    {
                        "question": "=1+2",
                        "plain": {"text": "无技能", "checks": {"数量": False, "状态": False}},
                        "rebuilt": {"text": "  +<script>", "checks": {"数量": True, "状态": False}},
                        "original": {"text": "目标答卷", "checks": {"数量": True, "状态": True}},
                    }
                ],
                "points": [{"calls": 9, "sr": 0, "u": 0.5}],
            }
        ],
        "summary": {
            "plain": {"sr": 0, "u": 0},
            "rebuilt": {"sr": 0, "u": 0.5},
            "original": {"sr": 1, "u": 1},
            "nsr": 0,
            "nu": 0.5,
        },
        "usage": [{"role": "builder", "model": "build-sim", "total_tokens": 170}],
        "cost": None,
        "events": [{"title": "保留附加项目", "original_id": 11}],
        "error": "",
        "additional": {"name": "额外注记"},
    }


class StudyArchiveTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()

    def test_read_only_roundtrip_files_and_escaped_reports(self):
        batch = sample()
        folder = archive.save(self.root, batch)
        self.assertEqual(folder, self.root / "技能实验" / batch["id"])
        for filename, body in batch["trials"][0]["files"].items():
            self.assertEqual((folder / "第1次" / filename).read_bytes(), body.encode())
        report = (folder / "结果报告.html").read_text(encoding="utf-8")
        for expected in (
            "&lt;script&gt;",
            "第 1 题未通过",
            "状态",
            "50.00%",
            "NU",
            "NSR",
            "170",
            "未完整返回",
            "未估算费用",
        ):
            self.assertIn(expected, report)
        self.assertNotIn("<script", report)
        with (folder / "逐题明细.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["题面"], "'=1+2")
        self.assertEqual(rows[1]["最终答复"], "'  +<script>")
        self.assertEqual(rows[1]["通过项"], "1")
        self.assertTrue((folder / "观测点.csv").is_file())
        self.assertTrue((folder / "调用记录.csv").is_file())
        (folder / "第1次/SKILL.md").write_text("不应被读取", encoding="utf-8")
        with patch.object(Path, "write_text", side_effect=AssertionError("回放不能写入")):
            self.assertEqual(archive.load(self.root, batch["id"]), batch)

    def test_unfinished_batches_and_broken_records(self):
        self.assertEqual(archive.list_batches(self.root), [])
        stopped = {**sample(1), "status": "stopped", "summary": {}, "trials": []}
        failed = {
            **sample(3),
            "status": "failed",
            "summary": {},
            "error": "<script>",
            "trials": [{"seed": 42, "target_calls": 1, "files": {}, "rows": []}],
        }
        for batch in (failed, stopped):
            folder = archive.save(self.root, batch)
            self.assertEqual(archive.load(self.root, batch["id"]), batch)
            report = (folder / "结果报告.html").read_text(encoding="utf-8")
            self.assertIn("实验未完成", report)
            self.assertIn("已记录响应", report)
            self.assertIn("费用不完整", report)
            self.assertNotIn("三组留出评测", report)
            self.assertNotIn("<script", report)
        other = archive.save(self.root, sample(2)) / "批次.json"
        for corruption in ("[", "[]", json.dumps(sample(1)), json.dumps({**sample(2), "trials": []})):
            other.write_text(corruption, encoding="utf-8")
            rows = archive.list_batches(self.root)
            self.assertEqual([b["id"] for b in rows], [failed["id"], stopped["id"]])
            self.assertEqual(set(rows[0]), {"id", "started", "title", "status", "task", "models"})

    def test_no_overwrite_or_partial_publication(self):
        with patch.object(archive, "_html", side_effect=OSError("写入失败")), self.assertRaises(OSError):
            archive.save(self.root, sample())
        self.assertEqual(list((self.root / "技能实验").iterdir()), [])
        batch = sample()
        archive.save(self.root, batch)
        with self.assertRaises(FileExistsError):
            archive.save(self.root, {**batch, "title": "重复"})
        self.assertEqual(archive.load(self.root, batch["id"]), batch)

    def test_disallow_unexpected_filenames(self):
        for name in ("../bad", "COM1", "abc:bad", ".hidden", r"a\b", "", 1):
            with self.subTest(name=name), self.assertRaises(ValueError):
                archive.load(self.root, name)
            with self.subTest(name=name), self.assertRaises(ValueError):
                archive.save(self.root, {**sample(), "id": name})
        for name in ("../extra", "SKILL.md:ads", "rules.py", r"references\规则.md", "references/../file"):
            batch = sample()
            batch["trials"][0]["files"][name] = "不能导出"
            with self.subTest(name=name), self.assertRaises(ValueError):
                archive.save(self.root, batch)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_fail_closed_on_redirected_base(self):
        target = self.root / "other"
        target.mkdir()
        try:
            (self.root / "技能实验").symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest("当前账户不能创建符号链接")
        self.assertEqual(archive.list_batches(self.root), [])
        with self.assertRaises(ValueError):
            archive.save(self.root, sample())
        self.assertEqual(list(target.iterdir()), [])

    def test_same_file_comparisons_and_repeat_measurements(self):
        for version, choice, notice in (("1.4", 0, "固定保留 A"), (None, 1, "旧版按得分选择")):
            batch = sample(choice + 1)
            if version:
                batch["method_version"] = version
            trial = batch["trials"][0]
            files = trial["files"]
            trial["comparisons"] = [
                {"name": "选择方案", "scores": [0, 1], "selected": choice, "candidates": [files, files.copy()]}
            ]
            trial["checkpoints"] = [{"calls": n, "files": files.copy()} for n in (7, 9)]
            trial["points"].insert(0, {"calls": 7, "sr": 0.5, "u": 0.8})
            html = (archive.save(self.root, batch) / "结果报告.html").read_text(encoding="utf-8")
            self.assertIn(notice, html)
            self.assertIn("文件未变化，重复测量", html)
            self.assertNotIn("费用不完整", html)

    def test_repeated_trials_and_undefined_ratios(self):
        batch = sample()
        batch["repeats"] = 2
        batch["trials"].append({**batch["trials"][0], "seed": 43})
        batch["summary"].update(nsr=None, nu=None)
        batch["cost"] = 0.123456
        batch["trials"][0]["comparisons"] = [{"name": "比较 <script>", "scores": [4, 4], "selected": 0}]
        folder = archive.save(self.root, batch)
        self.assertTrue((folder / "第2次/references/规则.md").is_file())
        html = (folder / "结果报告.html").read_text(encoding="utf-8")
        self.assertEqual(html.count("无法计算"), 2)
        self.assertIn("第 2 次实验", html)
        self.assertIn("0.123456 美元", html)
        self.assertIn("同分未决", html)
        self.assertNotIn("<script", html)
