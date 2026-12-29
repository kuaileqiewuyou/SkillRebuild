"""仓配履约报告的导出、完整明细和未完成记录。"""

import csv
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from skillrebuild import study_behavior_report as report
from skillrebuild import study_metrics


def sample():
    answer = {
        "action": "=1+2",
        "state": {"库存": "<script>x</script>"},
        "behavior": {"<拣货>": False, "运输": True},
        "text": "<交付单>",
        "checks": {"<总量>": True},
    }
    rows = [
        {
            "category": "@样本<仓>",
            "question": "+<订单>",
            "repeat": i,
            "plain": {**answer, "checks": {"总量": False}},
            "rebuilt": answer,
            "original": answer,
        }
        for i in (1, 2)
    ]
    run = {
        "seed": 42,
        "target_calls": 96,
        "rows": rows,
        "files": {"SKILL.md": "正文", "references/<例外>.md": "分支"},
        "comparisons": [
            {"name": "<方案>", "scores": [0, 2, 3, 2, 2, 4], "selected": 5, "evidence": [{}]},
            {"name": "规则表", "scores": [3, 3, 2], "selected": 0, "evidence": [{}, {}]},
        ],
        "points": [study_metrics.point(rows)],
    }
    return {
        "status": "completed",
        "trials": [run],
        "test_count": 1,
        "eval_repeats": 2,
        "repeats": 1,
        "summary": study_metrics.summarize(rows),
        "by_task": study_metrics.by_task(rows),
        "intervals": study_metrics.intervals(rows),
    }


class BehaviorReportTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.batch = sample()

    def read(self, name):
        with (self.folder / name).open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))

    def test_csv_counts_and_formula_hardening(self):
        report.export(self.folder, self.batch)
        detail = self.read("行为明细.csv")
        self.assertEqual(len(detail), 6)
        self.assertEqual({r["评测轮次"] for r in detail}, {"1", "2"})
        self.assertEqual(detail[0]["题面"], "'+<订单>")
        self.assertEqual(detail[0]["提交操作"], "'=1+2")
        self.assertIn("<拣货>", detail[0]["行为判分"])
        data = self.read("任务得分.csv")
        self.assertEqual(len(data), 3)
        rebuilt = next(item for item in data if item["组别"] == "重建技能")
        self.assertEqual(rebuilt["任务"], "'@样本<仓>")
        self.assertEqual(rebuilt["不同题数"], "1")
        self.assertEqual(rebuilt["整题成功数"], "2")
        self.assertEqual(rebuilt["行为项总数"], "4")
        self.assertEqual(rebuilt["U"], "0.5")
        self.assertEqual(rebuilt["NSR"], "1.0")
        self.assertEqual(rebuilt["NU"], "")

    def test_html_has_all_arms_and_escaped_evidence(self):
        html = report.results(self.batch) + report.trial(1, self.batch["trials"][0], True)
        for item in (
            "任务宏平均",
            "95% 区间",
            "F 4",
            "同分按顺序保留",
            "NU 无法计算",
            "第 2 轮 · 第 1 题",
            "&lt;script&gt;",
            "&lt;方案&gt;",
            "&lt;订单&gt;",
            "&lt;拣货&gt;",
            "&lt;交付单&gt;",
            "重建技能 成功（行为 1/2）",
            "无技能 未通过（行为 1/2）",
        ):
            self.assertIn(item, html)
        self.assertNotIn("<script>", html)
        self.assertNotIn("<总量>", html)
        self.assertEqual(html.count("<details>"), 2)
        self.assertEqual(html.count("中间行为核验"), 6)

    def test_incomplete_runs_have_no_partial_score(self):
        batch = {"status": "failed", "trials": [{"seed": 41, "target_calls": 2}, self.batch["trials"][0]]}
        report.export(self.folder, batch)
        self.assertEqual(len(self.read("行为明细.csv")), 6)
        self.assertEqual(self.read("任务得分.csv"), [])
        self.assertNotIn("封存版留出得分", report.trial(2, batch["trials"][1], False))
        self.assertNotIn("逐题操作", report.trial(1, batch["trials"][0], False))
