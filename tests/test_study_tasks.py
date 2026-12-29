"""离线验证题序、评测隔离、功能检查和自建 Skill 文本。"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from skillrebuild.study_tasks import TASKS, cases, grade, public_brief


class StudyTaskTests(unittest.TestCase):
    def test_isolated_seeded_cases(self):
        self.assertEqual(set(TASKS), {"clean", "report", "table"})
        for key in TASKS:
            with self.subTest(key=key):
                dev = cases(key, 42, "dev")
                test = cases(key, 42, "test")
                self.assertEqual((len(dev), len(test), len(set(dev + test))), (96, 6, 102))
                self.assertEqual(dev, cases(key, 42, "dev"))
                self.assertNotEqual(dev, cases(key, 43, "dev"))
                self.assertCountEqual(dev, cases(key, 43, "dev"))
                self.assertEqual(test, cases(key, 43, "test"))
                dev.clear()
                self.assertEqual(len(cases(key, 42, "dev")), 96)

    def test_public_instructions_and_two_text_files_per_task(self):
        for key, private in (("clean", "D2"), ("report", "校准设备"), ("table", "持平")):
            directory = ROOT / "datasets" / "study" / key
            skill = (directory / "SKILL.md").read_text(encoding="utf-8")
            rules = (directory / "references" / "规则.md").read_text(encoding="utf-8")
            self.assertIn("references/规则.md", skill)
            self.assertIn(private, rules)
            self.assertNotIn(private, public_brief(key))
            self.assertIn("JSON", public_brief(key))
            self.assertNotIn(private, "".join(cases(key, 42, "dev")))

    def test_malformed_answers_fail_all_checks(self):
        for key in TASKS:
            for question in cases(key, 42, "dev") + cases(key, 42, "test"):
                invalid = grade(key, question, "")
                self.assertEqual(len(invalid), 4)
                self.assertTrue(all(v is False for v in invalid.values()))
                for response in (None, "[]", "1", "{", "null", '"{}"', "说明 {}", "{}"):
                    self.assertEqual(grade(key, question, response), invalid)

    def verify_holdout(self, key, fields, answers):
        for question, answer in zip(cases(key, 7, "test"), answers, strict=True):
            with self.subTest(key=key, question=question):
                row = dict(zip(fields, answer, strict=True))
                self.assertEqual(grade(key, question, json.dumps(row)), dict.fromkeys(fields, True))
                for name in fields:
                    wrong = {**row, name: None}
                    expected = {k: k != name for k in fields}
                    self.assertEqual(grade(key, question, json.dumps(wrong)), expected)

    def test_inventory_boundaries(self):
        self.verify_holdout(
            "clean",
            ["货号", "库位", "数量", "状态"],
            [
                ("C02", "B4", 0, "补录"),
                ("D17", "X7", 0, "复核"),
                ("E08", "D2", 0, "正常"),
                ("F23", "X7", 14, "正常"),
                ("G31", "B4", 50, "正常"),
                ("H16", "D2", 50, "复核"),
            ],
        )

    def test_report_priority(self):
        self.verify_holdout(
            "report",
            ["标题", "摘要", "结论", "建议"],
            [
                ("R09-耐磨测试", "通过5/5件", "通过", "归档"),
                ("R14-冲击测试", "通过6/7件", "待定", "复测"),
                ("R26-承重测试", "通过3/5件", "未通过", "返工"),
                ("R38-耐热测试", "通过6/9件", "未通过", "返工"),
                ("R51-耐磨测试", "通过7/7件", "无效", "校准设备"),
                ("R67-冲击测试", "通过8/9件", "无效", "校准设备"),
            ],
        )

    def test_table_negative_and_tie(self):
        self.verify_holdout(
            "table",
            ["东区净量", "西区净量", "合计", "领先"],
            [
                (5, 5, 10, "持平"),
                (6, 4, 10, "东区"),
                (-1, 7, 6, "西区"),
                (6, -2, 4, "东区"),
                (7, 9, 16, "西区"),
                (8, 9, 17, "西区"),
            ],
        )

    def test_structure_and_strict_numeric_types(self):
        question = cases("clean", 1, "test")[0]
        correct = '{"库位":"B4","状态":"补录","数量":0,"货号":"C02"}'
        self.assertTrue(all(grade("clean", question, correct).values()))
        for value in ("false", '"0"', "0.0"):
            self.assertFalse(grade("clean", question, correct.replace(":0,", ":" + value + ","))["数量"])
        for source in (
            correct[:-1] + ',"数量":0}',
            correct[:-1] + ',"备注":""}',
            "```json\n" + correct + "\n```",
        ):
            self.assertFalse(any(grade("clean", question, source).values()))

    def test_unknown_inputs(self):
        with self.assertRaises(ValueError):
            cases("unknown", 42, "dev")
        with self.assertRaises(ValueError):
            cases("clean", 42, "unknown")
        with self.assertRaises(ValueError):
            cases("clean", True, "test")
        with self.assertRaises(ValueError):
            public_brief("unknown")
        with self.assertRaises(ValueError):
            grade("clean", cases("table", 42, "test")[0], "{}")
