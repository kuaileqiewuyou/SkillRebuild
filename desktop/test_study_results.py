"""仅用临时内存样本验证三组指标与原始回答。"""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from desktop.study_results import StudyResults, usage_text
from desktop.theme import scroll, style


def fixture():
    def trial(seed):
        rows = []
        for n in (1, 2):
            item = {"question": f"题目 {seed} / {n}"}
            for key in ("plain", "rebuilt", "original"):
                ok = key == "original" or (key == "rebuilt" and n == 1)
                item[key] = {
                    "text": f"<img src='file:///untrusted'> {key} {seed} / {n}",
                    "checks": {"编号": True, "缺失值": ok},
                }
            rows.append(item)
        return {
            "seed": seed,
            "target_calls": 6,
            "points": [{"calls": 2, "sr": 0, "u": 0.5}, {"calls": 6, "sr": 0.5, "u": 0.75}],
            "rows": rows,
        }

    return {
        "summary": {
            "plain": {"sr": 0, "u": 0.5},
            "rebuilt": {"sr": 0.5, "u": 0.75},
            "original": {"sr": 1, "u": 1},
            "nsr": 0.5,
            "nu": 0.5,
        },
        "trials": [trial(42), trial(43)],
        "usage": [{"role": "target", "total_tokens": 125}] * 24,
        "cost": 0.00075,
    }


def workflow():
    batch = fixture()
    batch.update(
        task="fulfillment",
        eval_repeats=2,
        by_task={
            "常规出库": {**batch["summary"], "rebuilt": {"sr": 1.0, "u": 0.5}, "nsr": 1.0, "nu": 0},
            "跨仓拆单": {**batch["summary"], "rebuilt": {"sr": 0.0, "u": 1.0}, "nsr": 0.0, "nu": 1.0},
        },
        intervals={"sr": [-0.125, 1.0], "u": [0.0, 0.25]},
    )
    for trial in batch["trials"]:
        rows = []
        for i, source in enumerate(trial["rows"], 1):
            for n in (1, 2):
                item = {
                    **source,
                    "question": f"订单 {i}",
                    "category": "常规出库" if i == 1 else "跨仓拆单",
                    "repeat": n,
                }
                for key in ("plain", "rebuilt", "original"):
                    item[key] = {
                        **source[key],
                        "behavior": {
                            "执行分配": True,
                            "选择运输": key == "original" or (i == 2 and key == "rebuilt"),
                        },
                        "action": f"{key} 处理第 {i} 张订单，评测 {n}",
                        "state": {"出库": 5, "备注": "<img>"},
                    }
                rows.append(item)
        trial["rows"] = rows
    return batch


class StudyResultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() == "offscreen":
            for font in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "seguisb.ttf"):
                QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font)
        style(cls.app)

    def setUp(self):
        self.panel = StudyResults()
        self.area = scroll(self.panel)
        self.addCleanup(self.area.deleteLater)
        self.addCleanup(self.area.close)
        self.area.resize(480, 630)
        self.area.show()
        self.batch = fixture()
        self.panel.load(self.batch)
        self.app.processEvents()

    def test_metrics_and_hover(self):
        w = self.panel
        self.assertIn("12 次", w.count.text())
        self.assertIn("2/4", w.scores["rebuilt", "sr"].text())
        self.assertEqual(w.scores["rebuilt", "u"].text(), "75.00%")
        self.assertIn("50.00%", w.rates["nsr"].text())
        self.assertIn("24 次", w.usage.text())
        self.assertIn("3,000", w.usage.text())
        self.assertIn("0.00075 美元", w.usage.text())
        self.assertEqual(w.curve.points, [(2, 0, 0.5), (6, 0.5, 0.75)])
        w.curve.sampled.emit(w.curve.points[0])
        self.assertIn("2 次", w.calls.text())
        self.assertIn("50.00%", w.u.text())
        self.assertEqual(self.area.horizontalScrollBar().maximum(), 0)

    def test_group_preserves_question_and_switches_trial(self):
        w = self.panel
        self.assertEqual(w.question.currentIndex(), 1)
        self.assertIn("缺失值", w.verdict.text())
        self.assertEqual(w.verdict.textFormat(), Qt.PlainText)
        self.assertIn("<img", w.answer.toPlainText())
        w.tabs["original"].click()
        self.assertEqual(w.question.currentIndex(), 1)
        self.assertIn("全部通过", w.verdict.text())
        self.assertIn("original 42 / 2", w.answer.toPlainText())
        w.trial.setCurrentIndex(1)
        self.assertIn("rebuilt 43 / 2", w.answer.toPlainText())
        w.question.setCurrentIndex(0)
        self.assertIn("rebuilt 43 / 1", w.answer.toPlainText())
        w.load(None)
        self.assertTrue(w.empty.isVisible())
        self.assertEqual(w.answer.toPlainText(), "")

    def test_partial_usage_and_single_observation(self):
        w = self.panel
        self.batch["summary"].update(nu=None, nsr=-0.125)
        self.batch["trials"][0]["points"].pop(0)
        self.batch["usage"][1] = {"role": "builder", "total_tokens": None}
        self.batch["cost"] = None
        w.load(self.batch)
        self.app.processEvents()
        self.assertIn("不适用", w.rates["nu"].text())
        self.assertIn("-12.50%", w.rates["nsr"].text())
        self.assertEqual(w.usage.text().count("未知"), 2)
        self.assertIn("单个观测点", w.calls.text())
        self.assertFalse(w.curve.isVisible())
        self.assertEqual(self.area.horizontalScrollBar().maximum(), 0)
        self.batch.update(cost=0.0000001)
        self.assertIn("不足 0.000001 美元", usage_text(self.batch))

    def test_behavior_summary_tasks_and_legacy_reload(self):
        w = self.panel
        w.load(workflow())
        self.app.processEvents()
        self.assertIn("2 道独立题", w.scope.text())
        self.assertIn("2 次重建", w.scope.text())
        self.assertIn("每组 8 份答卷", w.scope.text())
        self.assertIn("行为效用", w.u_title.text())
        self.assertIn("4/8", w.scores["rebuilt", "sr"].text())
        self.assertIn("-12.5 至 +100.0", w.interval.text())
        self.assertEqual(self.area.horizontalScrollBar().maximum(), 0)
        w.category.setCurrentIndex(1)
        self.assertIn("4/4", w.scores["rebuilt", "sr"].text())
        self.assertIn("1 道独立题", w.scope.text())
        self.assertEqual(w.question.count(), 2)
        self.assertFalse(w.interval.isVisible())
        self.assertIn("整题通过", w.verdict.text())
        self.assertIn("行为 1/2", w.verdict.text())
        w.category.setCurrentIndex(2)
        self.assertIn("0/4", w.scores["rebuilt", "sr"].text())
        self.assertIn("行为 2/2", w.verdict.text())
        w.category.setCurrentIndex(0)
        self.assertTrue(w.interval.isVisible())
        self.assertEqual(w.question.count(), 4)
        w.load(self.batch)
        self.assertIn("字段通过率", w.u_title.text())
        self.assertFalse(w.parts.isVisible())
        self.assertFalse(w.interval.isVisible())
        self.assertFalse(w.category.isVisible())
        self.assertEqual(w.question.count(), 2)

    def test_behavior_keeps_repeat_and_renders_plain_text(self):
        w = self.panel
        w.load(workflow())
        w.question.setCurrentIndex(1)
        self.assertIn("评测 2", w.question.currentText())
        w.part_tabs["action"].click()
        self.assertIn("rebuilt 处理第 1 张订单，评测 2", w.answer.toPlainText())
        w.tabs["original"].click()
        self.assertIn("original 处理第 1 张订单，评测 2", w.answer.toPlainText())
        w.part_tabs["state"].click()
        self.assertIn('"备注": "<img>"', w.answer.toPlainText())
        w.tabs["rebuilt"].click()
        w.part_tabs["behavior"].click()
        self.assertIn("未通过    选择运输", w.answer.toPlainText())
        w.part_tabs["text"].click()
        self.assertIn("rebuilt 42 / 1", w.answer.toPlainText())
        w.trial.setCurrentIndex(1)
        self.assertIn("rebuilt 43 / 2", w.answer.toPlainText())
        self.assertIn("未通过字段", w.answer.toPlainText())
        self.assertEqual(self.area.horizontalScrollBar().maximum(), 0)
