"""结果页只消费内存中的虚构答卷。"""

import os
import unittest
from unittest.mock import patch

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from desktop.ocean_analysis import AnalysisPage
from desktop.theme import scroll, style


def result(skill="tide", trial=1, hits=23, plain=11, total=24):
    rate = (hits - plain) / (total - plain) if total > plain else None
    return {
        "skill": skill,
        "title": {"tide": "潮位分区", "flag": "旗语译码"}[skill],
        "trial": trial,
        "seed": trial + 41,
        "calls": 9,
        "original": total,
        "plain": plain,
        "hits": hits,
        "rate": rate,
        "first80": 8 if rate is not None and rate >= 0.8 else None,
        "points": [
            {"stage": 0, "calls": 0, "hits": plain, "rate": 0.0 if rate is not None else None},
            {
                "stage": 1,
                "calls": 4,
                "hits": 16,
                "rate": (16 - plain) / (total - plain) if rate is not None else None,
            },
            {"stage": 2, "calls": 8, "hits": hits, "rate": rate},
            {"stage": 3, "calls": 9, "hits": hits, "rate": rate},
        ],
        "rows": [
            {
                "group": f"分区 {i % 4 + 1}",
                "correct": i < hits,
                "reference": "低位",
                "question": f"潮位读数 {i} 应归入哪一档？",
                "plain": "中位",
                "original": "低位",
                "answer": "低位" if i < hits else "中位",
            }
            for i in range(total)
        ],
    }


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() == "offscreen":
            for font in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "seguisb.ttf"):
                QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font)
        style(cls.app)

    def setUp(self):
        self.page = AnalysisPage()
        self.wrapper = scroll(self.page)
        self.addCleanup(self.wrapper.close)
        self.wrapper.resize(740, 620)
        self.wrapper.show()
        self.app.processEvents()

    def test_select_and_replay(self):
        p = self.page
        self.assertTrue(p.empty.isVisible())
        runs = [result(skill, n, 21 + n) for n in (1, 2, 3) for skill in ("flag", "tide")]
        p.load({"runs": runs}, 3)
        self.app.processEvents()
        self.assertEqual(p.index, 3)
        self.assertEqual(p.scores["hits"][0].text(), "23 / 24")
        self.assertIn("23.0", p.summary.text())
        self.assertIn("92.31%", p.summary.text())
        self.assertIn("84.62%–100.00%", p.summary.text())
        self.assertIn("8 次", p.attained.text())
        self.assertTrue(p.width() <= 740)
        p.skill.setCurrentIndex(0)
        self.assertEqual(p.index, 2)
        p.trial.setCurrentIndex(2)
        self.assertEqual(p.index, 4)
        selected = []
        p.replay.connect(selected.append)
        p.replay_button.click()
        self.assertEqual(selected, [4])
        p.load(None)
        self.assertTrue(p.empty.isVisible())
        self.assertFalse(p.canvas.isVisible())

    def test_details(self):
        p = self.page
        p.load({"runs": [result()]})
        self.assertFalse(p.summary.isVisible())
        self.assertEqual(p.table.rowCount(), 1)
        p.tabs[1].click()
        self.assertEqual(p.table.rowCount(), 24)
        p.tabs[2].click()
        self.assertEqual(p.table.rowCount(), 4)
        p.load({"runs": [result(hits=24)]})
        self.assertEqual(p.table.rowCount(), 24)
        p.tabs[0].click()
        self.assertTrue(p.no_errors.isVisible())

    def test_non_positive_gap_and_negative_rate(self):
        p = self.page
        p.load({"runs": [result(hits=20, plain=24), result(trial=2, hits=10)]})
        self.assertEqual(p.rate.text(), "不适用")
        self.assertIn("有效 1/2", p.summary.text())
        self.assertFalse(p.attained.text())
        p.trial.setCurrentIndex(1)
        self.assertEqual(p.rate.text(), "-7.69%")
        self.assertIn("未观测", p.attained.text())
        p.curve.sampled.emit(p.curve.points[1])
        self.assertIn("4 次", p.point.text())
        self.assertIn("属性推断", p.point.text())
