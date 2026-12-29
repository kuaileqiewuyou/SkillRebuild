"""仅审查固定课堂数据，离线检查划分、规则覆盖与简单猜测的得分。"""

import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from skillrebuild.classroom_bank import SKILLS
from skillrebuild.sea_tasks import SKILLS as LEGACY
from skillrebuild.sea_tasks import target


class ClassroomBankTests(unittest.TestCase):
    def test_separate_partitions_and_legacy_bank(self):
        self.assertEqual(set(SKILLS), {"tide", "flag", "buoy"})
        for key, task in SKILLS.items():
            with self.subTest(skill=key):
                dev, test = task["dev"], task["test"]
                self.assertEqual(task["title"], LEGACY[key]["title"])
                self.assertEqual((len(dev), len(test)), (12, 24))
                self.assertEqual(len(set(dev + test)), 36)
                self.assertNotEqual(test, LEGACY[key]["test"])

    def test_pilot_has_separate_balanced_questions(self):
        task = SKILLS["tide"]
        pilot = task["pilot"]
        self.assertEqual(len(set(pilot)), 6)
        self.assertTrue(set(pilot).isdisjoint(task["dev"] + task["test"]))
        counts = Counter(target("tide", q) for q in pilot)
        self.assertEqual(counts, {"低位": 2, "中位": 2, "高位": 2})

    def test_tide_balance_and_boundary_cases(self):
        dev, test = SKILLS["tide"]["dev"], SKILLS["tide"]["test"]
        self.assertTrue({27, 30, 71, 74}.issubset(dev))
        self.assertTrue({28, 29, 72, 73}.issubset(test))
        for questions in (dev, test):
            n = len(questions) // 3
            counts = Counter(target("tide", q) for q in questions)
            self.assertEqual(counts, {"低位": n, "中位": n, "高位": n})
            for wording in range(3):
                group = questions[wording::3]
                self.assertEqual({q // 25 for q in group}, {0, 1, 2, 3})
                counts = Counter(target("tide", q) for q in group)
                self.assertEqual(len(counts), 3)
                self.assertLessEqual(max(counts.values()) - min(counts.values()), 1)

        # 开发题允许多个相邻整数分界，只有留出边界题能区分这些假设。
        def matches(q, lower, upper):
            answer = "低位" if q < lower else "中位" if q < upper else "高位"
            return answer == target("tide", q)

        for lower in (28, 29, 30):
            for upper in (72, 73, 74):
                self.assertTrue(all(matches(q, lower, upper) for q in dev))
                exact = all(matches(q, lower, upper) for q in test)
                self.assertEqual(exact, (lower, upper) == (29, 73))

    def test_flag_held_out_recombination(self):
        dev, test = SKILLS["flag"]["dev"], SKILLS["flag"]["test"]
        self.assertTrue(set(dev).isdisjoint(LEGACY["flag"]["dev"]))
        self.assertEqual(set(dev + test), {a + b for a in "ABCDEF" for b in "123456"})
        self.assertEqual(len({target("flag", q) for q in dev + test}), 36)
        for questions, n in ((dev, 2), (test, 4)):
            for column, alphabet in enumerate(("ABCDEF", "123456")):
                for symbol in alphabet:
                    indices = [i for i, q in enumerate(questions) if q[column] == symbol]
                    self.assertEqual(len(indices), n)
                    self.assertEqual(len({(i + i // 6) % 3 for i in indices}), min(3, n))

    def test_buoy_distinct_inputs_and_statistics(self):
        old = LEGACY["buoy"]
        seen = {tuple(sorted(xs)) for _, xs in old["dev"] + old["test"]}
        answers = set()
        for split, n in (("dev", 1), ("test", 2)):
            questions = SKILLS["buoy"][split]
            for wording in range(3):
                counts = Counter(channel for channel, _ in questions[wording::3])
                self.assertEqual(counts, dict.fromkeys("ABCD", n))
            for ch, xs in questions:
                ordered = tuple(sorted(xs))
                self.assertNotIn(ordered, seen)
                seen.add(ordered)
                self.assertEqual(len(xs), 5)
                self.assertEqual(len(set(xs)), 5)
                self.assertTrue(all(type(x) is int and 1 <= x <= 99 for x in xs))
                span = max(xs) - min(xs)
                self.assertNotIn(span, xs)
                statistics = {"A": min(xs), "B": max(xs), "C": ordered[2], "D": span}
                answer = int(target("buoy", (ch, xs)))
                self.assertEqual(answer, statistics[ch])
                self.assertNotIn(answer, answers)
                answers.add(answer)

    def test_buoy_shortcut_scores(self):
        test = SKILLS["buoy"]["test"]
        # 保守上界，允许看完留出答案再挑最常见的数或最有利的读数位置。
        by_channel = {ch: Counter() for ch in "ABCD"}
        positions = {ch: Counter() for ch in "ABCD"}
        for ch, xs in test:
            answer = int(target("buoy", (ch, xs)))
            by_channel[ch][answer] += 1
            if answer in xs:
                positions[ch][xs.index(answer)] += 1
        self.assertEqual(sum(max(c.values()) for c in by_channel.values()), 4)
        self.assertLessEqual(sum(max(c.values(), default=0) for c in positions.values()), 6)
        overall = sum(positions.values(), Counter())
        self.assertLessEqual(max(overall.values()), 4)
        for ch in "ABC":
            self.assertEqual(set(positions[ch]), set(range(5)))


if __name__ == "__main__":
    unittest.main()
