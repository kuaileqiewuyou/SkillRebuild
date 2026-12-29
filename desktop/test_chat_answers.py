import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from desktop.chat_answers import answer
from skillrebuild.ocean_method import build_batch


class ChatAnswerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch = build_batch(trials=3)
        cls.single = build_batch(skills=["tide"])

    def test_scope(self):
        self.assertIn("没有", answer(None, "summary"))
        self.assertIn("潮位分区", answer(self.single, "summary", "flag"))
        self.assertIn("没有第 3 次", answer(self.single, "summary", "tide", 3))
        self.assertIn("原始答对数", answer(None, "guide"))

    def test_single_summary(self):
        result = answer(self.single, "summary")
        for text in ("22/24", "多答对 14 题", "87.5%"):
            self.assertIn(text, result)
        self.assertEqual(result, answer(self.batch, "summary", "tide", 1))

    def test_groups(self):
        result = answer(self.batch, "summary", "all")
        self.assertIn("浮标统计", result.splitlines()[0])
        for text in ("22.67/24", "20–24", "94.44%", "复用"):
            self.assertIn(text, result)
        subset = answer(self.batch, "summary", "flag", 2)
        self.assertIn("20/24", subset)
        self.assertNotIn("潮位分区", subset)

    def test_mistakes(self):
        result = answer(self.batch, "mistakes")
        for text in ("答错 10 次", "读数 29", "旗语 B3", "正确答案"):
            self.assertIn(text, result)
        self.assertIn("全部答对", answer(self.batch, "mistakes", "buoy"))
        self.assertIn("共错 4 题", answer(self.batch, "mistakes", "flag", 2))

    def test_process_and_files(self):
        result = answer(self.single, "process")
        for text in ("中位区较窄", "9 次本地", "2 次比较未决"):
            self.assertIn(text, result)
        self.assertIn("18 份", answer(self.batch, "files"))
        self.assertIn("2 份", answer(self.batch, "files", "tide", 2))
        self.assertIn("82 次", answer(self.batch, "process"))

    def test_guide_and_invalid_denominator(self):
        self.assertIn("（22 − 8）÷（24 − 8）= 87.5%", answer(self.single, "guide"))
        batch = deepcopy(self.single)
        batch["runs"][0].update(original=8, rate=None)
        self.assertIn("无法计算", answer(batch, "guide"))
        self.assertIn("不适用", answer(batch, "summary"))

    def test_answers_are_plain_text_and_non_mutating(self):
        before = deepcopy(self.batch)
        for kind in ("summary", "mistakes", "files", "guide", "process"):
            result = answer(self.batch, kind)
            self.assertNotRegex(result, r"[：:*`]")
        self.assertEqual(before, self.batch)
