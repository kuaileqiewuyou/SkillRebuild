"""行为检查与最终交付独立，按任务汇总后才计算相对恢复率。"""

import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from skillrebuild import study_metrics as metrics


def answer(ok, passed, total=1):
    return {
        "text": "交付结果",
        "action": "操作单",
        "state": {},
        "checks": {"单号": True, "合计": ok},
        "behavior": {f"检查{i}": i < passed for i in range(total)},
    }


def row(category="常规", question="甲", repeat=1, *, plain=None, rebuilt=None, original=None):
    return {
        "category": category,
        "question": question,
        "repeat": repeat,
        "plain": plain or answer(False, 0),
        "rebuilt": rebuilt or answer(True, 1),
        "original": original or answer(True, 1),
    }


class StudyMetricsTests(unittest.TestCase):
    def test_pool_checks_first_and_macro_average_tasks(self):
        rows = [
            row(rebuilt=answer(True, 0, 3)),
            row(question="乙", rebuilt=answer(False, 1)),
            row(category="退货", question="丙", rebuilt=answer(True, 2, 2), original=answer(False, 0)),
        ]
        per_task = metrics.by_task(rows)
        self.assertEqual(per_task["常规"]["rebuilt"], {"sr": 0.5, "u": 0.25})
        self.assertEqual(per_task["退货"]["rebuilt"], {"sr": 1, "u": 1})
        self.assertIsNone(per_task["退货"]["nu"])
        self.assertEqual(metrics.counts(rows, "rebuilt"), (2, 3, 3, 6))
        scores = metrics.summarize(rows)
        self.assertEqual(scores["rebuilt"], {"sr": 0.75, "u": 0.625})
        self.assertEqual(scores["nsr"], 1.5)
        self.assertEqual(scores["nu"], 1.25)
        points = [{"category": r["category"], "rebuilt": r["rebuilt"]} for r in rows]
        self.assertEqual(metrics.point(points), scores["rebuilt"])

    def test_negative_and_nonpositive_denominators(self):
        rows = [
            row(plain=answer(True, 1, 2), rebuilt=answer(False, 0), original=answer(True, 0)),
            row(question="乙", rebuilt=answer(False, 0), original=answer(True, 0)),
        ]
        result = metrics.summarize(rows)
        self.assertEqual(result["nsr"], -1)
        self.assertIsNone(result["nu"])
        rows[0].update(original=answer(False, 1, 2))
        result = metrics.summarize(rows)
        self.assertIsNone(result["nsr"])
        self.assertIsNone(result["nu"])
        rows[0].update(original=answer(False, 2, 2))
        self.assertEqual(metrics.summarize(rows)["nu"], -1)

    def test_single_task_different_behavior_counts_by_arm(self):
        rows = [
            row(rebuilt=answer(False, 1, 3), original=answer(True, 3, 4)),
            row(repeat=2, rebuilt=answer(False, 2, 2), original=answer(True, 1)),
        ]
        result = metrics.summarize(rows)
        self.assertEqual(result["rebuilt"], {"sr": 0, "u": 0.6})
        self.assertEqual(result["nu"], 0.75)
        self.assertEqual(result["nsr"], 0)
        span = metrics.intervals(rows)
        for value in span["u"]:
            self.assertAlmostEqual(value, 0.6)
        self.assertEqual(span["sr"], [0, 0])

    def test_paired_question_clusters_and_task_strata(self):
        # 每道题在两轮重建里分别有一次全对、一次全错。以单份答卷为单位抽样会夸大波动。
        rows = [
            row(question=q, rebuilt=answer(ok, int(ok)), repeat=i)
            for _ in range(2)
            for q in ("甲", "乙", "丙")
            for i, ok in enumerate((True, False), 1)
        ]
        rows.append(row(category="退货", question="丁", plain=answer(True, 1), rebuilt=answer(False, 0)))
        self.assertEqual(metrics.intervals(rows), {"sr": [-0.25, -0.25], "u": [-0.25, -0.25]})
        for rec in rows:
            rec["plain"] = deepcopy(rec["rebuilt"])
        self.assertEqual(metrics.intervals(rows), {"sr": [0, 0], "u": [0, 0]})

    def test_bootstrap_reproducibility_and_no_pseudoreplication(self):
        rows = [row(question=str(i), rebuilt=answer(i % 2 == 0, i % 3, 2)) for i in range(21)]
        span = metrics.intervals(rows, 987)
        self.assertEqual(span, metrics.intervals(rows[::-1] * 5, 987))
        for metric in ("sr", "u"):
            low, high = span[metric]
            self.assertLess(low, 0.5)
            self.assertGreater(high, 0.5)
            self.assertGreaterEqual(low, 0)
            self.assertLessEqual(high, 1)

    def test_invalid_records(self):
        for data in ([], None, [None], [{}], [row(repeat=0)], [row(repeat=True)], [row(category=" ")]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                metrics.summarize(data)
        for key in ("checks", "behavior"):
            for bad in ({}, {"x": 1}, {"x": "False"}, {"": True}, None, [True]):
                item = row()
                item["rebuilt"][key] = bad
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    metrics.summarize([item])
        with self.assertRaises(ValueError):
            metrics.counts([row()], "unknown")
        with self.assertRaises(ValueError):
            metrics.intervals([row(question="")])
        with self.assertRaises(ValueError):
            metrics.intervals([row()], True)
