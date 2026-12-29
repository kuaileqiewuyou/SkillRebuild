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
