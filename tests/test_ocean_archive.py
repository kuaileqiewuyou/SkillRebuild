"""仅使用临时目录验证离线记录的发布、重读与导出。"""

import csv
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from skillrebuild import ocean_archive as archive


def sample(number=1):
    return {
        "protocol": "ocean-method-v1",
        "id": f"20261229_1400{number:02d}_000000",
        "started": f"2026-12-29 14:00:{number:02d}",
        "budget": 12,
        "seed": 42,
        "trials": 1,
        "skills": ["tide"],
        "extra": {"annotation": "保留附加字段"},
        "runs": [
            {
                "skill": "tide",
                "title": "潮位分区",
                "trial": 1,
                "seed": 42,
                "calls": 1,
                "plain": 0,
                "original": 1,
                "hits": 1,
                "rate": 1.0,
                "first80": 1,
                "points": [
                    {"calls": 0, "hits": 0, "rate": 0.0, "stage": 0},
                    {"calls": 1, "hits": 1, "rate": 1.0, "stage": 3},
                ],
                "events": [
                    {
                        "stage": 3,
                        "title": "演示 <script>",
                        "question": "示例",
                        "observed": "高位",
                        "plain": "中位",
                        "choices": [{"name": "方案甲", "response": "高位"}],
                        "detail": "演示",
                        "decision": "保留",
                        "calls": 1,
                    }
                ],
                "rows": [
                    {
                        "question": " =1+1",
                        "reference": "高位",
                        "plain": "中位",
                        "original": "高位",
                        "answer": "高位",
                        "group": "边界",
                        "correct": True,
                    }
                ],
                "files": {"SKILL.md": "说明\n练习", "rules.json": '{"type":"tide"}'},
            }
        ],
    }


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_round_trip(self):
        batch = sample()
        path = archive.save(self.root, batch)
        self.assertEqual(archive.load(self.root, batch["id"]), batch)
        self.assertEqual(path, self.root.resolve() / "复现实验" / batch["id"])
        self.assertEqual(archive.list_batches(self.root)[0]["total_calls"], 1)
        for name, content in batch["runs"][0]["files"].items():
            file = path / "skills" / "tide" / "trial-01" / name
            self.assertEqual(file.read_bytes(), content.encode("utf-8"))
        for name, count in (("阶段记录", 1), ("留出明细", 1), ("观测点", 2), ("评分汇总", 1)):
            with (path / f"{name}.csv").open(encoding="utf-8-sig", newline="") as f:
                actual = list(csv.DictReader(f))
            self.assertEqual(len(actual), count)
            self.assertTrue(all(None not in row for row in actual))
            if name == "留出明细":
                self.assertEqual(actual[0]["题目"], "' =1+1")
        html = (path / "结果报告.html").read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script", html)
        self.assertIn("方案甲 → 高位", html)
        self.assertIn("逐文件验证", html)
        self.assertIn("100.00%", html)

    def test_no_overwrite_and_skip_corrupt(self):
        self.assertEqual(archive.list_batches(self.root), [])
        for index in (3, 2, 1):
            archive.save(self.root, sample(index))
        changed = sample()
        changed["seed"] = 100
        with self.assertRaises(FileExistsError):
            archive.save(self.root, changed)
        self.assertEqual(archive.load(self.root, changed["id"])["seed"], 42)
        path = self.root / "复现实验" / sample(2)["id"] / "批次.json"
        for broken in ("{", "[]", json.dumps(dict(sample(2), runs=[])), json.dumps(sample(3))):
            path.write_text(broken, encoding="utf-8")
            self.assertEqual(
                [r["id"] for r in archive.list_batches(self.root)], [sample(i)["id"] for i in (3, 1)]
            )

    def test_invalid_paths_and_incomplete_batches(self):
        for name in ("../escape", ".hidden", "COM1", "A:B", "a/b", "x\\y", ".", ".."):
            with self.subTest(name=name), self.assertRaises(ValueError):
                archive.save(self.root, dict(sample(), id=name))
            with self.assertRaises(ValueError):
                archive.load(self.root, name)
        bad = sample()
        bad["runs"][0]["files"]["../unexpected"] = "x"
        with self.assertRaises(ValueError):
            archive.save(self.root, bad)
        with self.assertRaises(ValueError):
            archive.save(self.root, dict(sample(), trials=2))
        with self.assertRaises(ValueError):
            archive.save(self.root, dict(sample(), skills=["../bad"]))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_interrupted_write_is_not_visible(self):
        with (
            patch.object(archive, "_html", side_effect=OSError("模拟写入错误")),
            self.assertRaises(OSError),
        ):
            archive.save(self.root, sample())
        self.assertEqual(list((self.root / "复现实验").iterdir()), [])
        archive.save(self.root, sample())

    def test_no_ratio_when_reference_has_no_gain(self):
        batch = sample()
        run = batch["runs"][0]
        run.update(plain=1, rate=None, first80=None)
        for point in run["points"]:
            point["rate"] = None
        path = archive.save(self.root, batch)
        with (path / "评分汇总.csv").open(encoding="utf-8-sig", newline="") as f:
            row = next(csv.DictReader(f))
        self.assertEqual(row["相对恢复率"], "")
        self.assertEqual(row["首次观测达80%"], "不适用")

    def test_multiple_trials_and_skills(self):
        batch = dict(sample(), skills=["tide", "flag", "buoy"], trials=3, runs=[])
        for skill in batch["skills"]:
            for trial in range(1, 4):
                run = dict(sample()["runs"][0], skill=skill, trial=trial)
                if trial == 3:
                    run.update(plain=1, rate=None, first80=None)
                batch["runs"].append(run)
        path = archive.save(self.root, batch)
        self.assertEqual(archive.list_batches(self.root)[0]["total_calls"], 9)
        self.assertEqual(len(list(path.glob("skills/*/*/SKILL.md"))), 9)
        html = (path / "结果报告.html").read_text(encoding="utf-8")
        self.assertEqual(html.count("<td>2/3</td>"), 3)
        self.assertEqual(html.count("100.00% – 100.00%"), 3)


if __name__ == "__main__":
    unittest.main()
