"""使用临时本地技能目录验证导入、评分与隔离。"""

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from skillrebuild import study_tasks
from skillrebuild.study_input import MAX_BENCHMARK_BYTES, load_task


def example():
    return {
        "title": "自建任务",
        "brief": "返回编号和状态两个字段",
        "dev": [f"例题{i}" for i in range(6)],
        "test": [
            {"question": "留出甲", "expected": {"编号": 1, "状态": "原始"}},
            {"question": "留出乙", "expected": {"状态": "复核", "编号": 2}},
        ],
    }


class InputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.folder = self.tmp / "自建技能"
        self.folder.mkdir()
        self.skill = self.folder / "SKILL.md"
        self.skill.write_text("# 说明\n只供原始组使用", encoding="utf-8-sig")
        self.benchmark = self.folder / "benchmark.json"
        self.save(example())

    def save(self, data):
        self.benchmark.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_bundled(self):
        for key, title in study_tasks.TASKS.items():
            with self.subTest(key=key):
                task = load_task(key)
                self.assertEqual((task.key, task.title, task.dev_count, task.test_count), (key, title, 96, 6))
                self.assertEqual(set(task.files), {"SKILL.md", "references/规则.md"})
                self.assertEqual(task.dev(42), study_tasks.cases(key, 42, "dev"))
                self.assertEqual(task.test(), study_tasks.cases(key, 1, "test"))
                q = task.test()[0]
                self.assertEqual(task.grade(q, "{}"), study_tasks.grade(key, q, "{}"))
                self.assertEqual(task.fingerprint, load_task(key, task.folder).fingerprint)
        self.benchmark.write_bytes(b"not json")
        task = load_task("clean", self.folder)
        self.assertEqual(task.files, {"SKILL.md": "# 说明\n只供原始组使用"})

    def test_snapshot_and_no_other_files(self):
        (self.folder / "notes.py").write_text("raise AssertionError('不要执行')", encoding="utf-8")
        (self.folder / "private.json").write_bytes(b"\xff" * 20)
        task = load_task("custom", self.folder)
        self.assertEqual(task.folder, self.folder)
        self.assertEqual((task.dev_count, task.test_count), (6, 2))
        self.assertEqual(task.title, "自建任务")
        self.assertEqual(task.brief, example()["brief"])
        self.assertEqual(task.dev(2), task.dev(2))
        self.assertNotEqual(task.dev(2), task.dev(3))
        self.assertCountEqual(task.dev(2), example()["dev"])
        self.assertIn("留出乙", task.test())
        self.assertFalse(set(task.test()) & set(task.dev(3)))
        task.files.clear()
        task.test().clear()
        task.dev(2).clear()
        self.assertEqual(list(task.files), ["SKILL.md"])
        self.assertNotIn("原始", repr(task))
        self.assertRegex(task.fingerprint, "^[0-9a-f]{64}$")
        changed = example()
        changed["test"][0]["expected"]["状态"] = "改动"
        self.save(changed)
        newer = load_task("custom", self.folder)
        self.assertNotEqual(task.fingerprint, newer.fingerprint)
        self.assertTrue(all(task.grade(task.test()[0], '{"状态":"原始","编号":1}').values()))
        self.assertNotIn("改动", repr(newer))
        self.skill.write_text("新说明", encoding="utf-8")
        self.assertNotEqual(newer.fingerprint, load_task("custom", self.folder).fingerprint)
        self.assertNotIn("新说明", task.files["SKILL.md"])

    def test_strict_grading(self):
        task = load_task("custom", self.folder)
        q = task.test()[0]
        for value in ("true", "1.0", '"1"', "null", "[]"):
            response = '{"编号":' + value + ',"状态":"原始"}'
            self.assertEqual(task.grade(q, response), {"编号": False, "状态": True})
        for value in (
            None,
            "[]",
            "",
            "{}",
            '{"编号":1}',
            '{"编号":1,"状态":"原始","多余":2}',
            '{"编号":1,"编号":1,"状态":"原始"}',
            '{"编号":NaN,"状态":"原始"}',
            '{"编号":1e999,"状态":"原始"}',
            '说明\n{"编号":1,"状态":"原始"}',
        ):
            with self.subTest(value=value):
                self.assertEqual(task.grade(q, value), {"编号": False, "状态": False})
        with self.assertRaises(ValueError):
            task.grade("例题1", "{}")
        with self.assertRaises(ValueError):
            task.dev(True)

    def test_invalid_questions(self):
        base = example()
        for key, value in (
            ("title", "  "),
            ("brief", 123),
            ("brief", "x" * 1501),
            ("dev", base["dev"][:5]),
            ("dev", [str(i) for i in range(97)]),
            ("dev", base["dev"] + [" 例题0 "]),
            ("dev", base["dev"] + ["留出甲"]),
            ("dev", base["dev"] + ["x" * 1201]),
            ("test", []),
            ("test", base["test"] * 13),
            ("test", base["test"] + [base["test"][0]]),
            ("test", [{"question": "A", "expected": {"x": [], "y": 0}}]),
            ("test", [{"question": "A", "expected": {"x": {}}}]),
            ("test", [{"question": "A", "expected": {}}]),
            ("test", [{"question": "A", "expected": {"x": "x" * 8300}}]),
            ("test", [*base["test"], {"question": "C", "expected": {"x": 0}}]),
            ("script", "ignored.py"),
        ):
            with self.subTest(field=key):
                self.save({**base, key: value})
                with self.assertRaises(ValueError):
                    load_task("custom", self.folder)
        for raw in ('{"title":1,"title":2}', "[", "[]", " " * (MAX_BENCHMARK_BYTES + 1)):
            self.benchmark.write_text(raw, encoding="utf-8")
            with self.assertRaises(ValueError):
                load_task("custom", self.folder)

    def test_encoding_size_and_required_files(self):
        for raw in (b"\xff", b"x\0y", b" ", b"x" * 5001):
            self.skill.write_bytes(raw)
            with self.assertRaises(ValueError):
                load_task("custom", self.folder)
        refs = self.folder / "references"
        refs.mkdir()
        self.skill.write_text("甲" * 4999, encoding="utf-8")
        (refs / "规则.md").write_text("乙", encoding="utf-8")
        self.assertEqual(len(load_task("custom", self.folder).files), 2)
        (refs / "规则.md").write_text("乙丙", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "5000"):
            load_task("custom", self.folder)
        with self.assertRaises(ValueError):
            load_task("clean", self.tmp)
        self.skill.write_text("甲", encoding="utf-8")
        self.benchmark.unlink()
        with self.assertRaisesRegex(ValueError, "benchmark.json"):
            load_task("custom", self.folder)

    def test_traversal_and_hardlinks(self):
        with self.assertRaises(ValueError):
            load_task("../clean", self.folder)
        with self.assertRaises(ValueError):
            load_task("custom", self.folder / ".." / self.folder.name)
        (self.tmp / "duplicate.md").hardlink_to(self.skill)
        with self.assertRaises(ValueError):
            load_task("custom", self.folder)

    def test_redirected_paths(self):
        link = self.tmp / "alias"
        try:
            link.symlink_to(self.folder, target_is_directory=True)
        except OSError:
            self.skipTest("本机没有创建符号链接的权限")
        with self.assertRaises(ValueError):
            load_task("custom", link)
        (self.folder / "references").symlink_to(self.tmp, target_is_directory=True)
        with self.assertRaises(ValueError):
            load_task("custom", self.folder)
        self.skill.unlink()
        self.skill.symlink_to(self.tmp / "missing")
        with self.assertRaises(ValueError):
            load_task("custom", self.folder)
