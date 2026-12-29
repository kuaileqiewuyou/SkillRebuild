"""研究工作台交互测试。读写仅发生在临时目录。"""
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from desktop.ocean_window import ResearchWindow
from skillrebuild.ocean_archive import list_batches


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))
        self.w = ResearchWindow(self.path)
        self.addCleanup(self.w.deleteLater)
        self.addCleanup(self.w.close)
        self.addCleanup(self.w.board.cancel)
        self.w.show()
        self.app.processEvents()

    def test_live_navigation_cancel_and_no_partial_results(self):
        w = self.w
        self.assertEqual(w.stack.currentIndex(), 0)
        w.create.click()
        w.setup.go.click()
        w.board.tick.click()
        self.assertFalse(w.board.timer.isActive())
        w.board.next.click()
        self.assertEqual(len(w.board.frames), 2)
        w.nav[0].click()
        self.assertTrue(w.status.isVisible())
        self.assertFalse(w.setup.go.isEnabled())
        w.status.click()
        w.board.stop.click()
        self.assertFalse(w.board.timer.isActive())
        self.assertTrue(w.setup.go.isEnabled())
        self.assertEqual(list_batches(self.path), [])

    def test_review_and_reuse(self):
        w = self.w
        w.configure("all")
        w.setup.trials.setCurrentIndex(1)
        w.setup.go.click()
        w.board.fast.click()
        self.assertEqual(len(w.latest["runs"]), 9)
        self.assertEqual(w.latest["runs"][0]["skill"], "tide")
        w.board.result.click()
        w.analysis.skill.setCurrentIndex(1)
        w.analysis.trial.setCurrentIndex(2)
        w.analysis.replay_button.click()
        self.assertEqual(w.board.trial_index, 5)
        w.board.selector.setCurrentIndex(0)
        w.board.jump(3)
        w.board.tabs[1].click()
        self.assertTrue(w.board.file_choice.isVisible())
        w.board.file_choice.setCurrentIndex(1)
        self.assertEqual(w.board.editor.toPlainText(), w.board.file_choice.itemData(1))
        w.board.tick.click()
        w.nav[5].click()
        self.assertFalse(w.board.timer.isActive())
        self.assertEqual(w.history.table.rowCount(), 1)
        w.setup.select("flag")
        w.history.actions[2].click()
        self.assertEqual(w.setup.key, "all")
        self.assertEqual(w.setup.trials.currentData(), 3)
        w.nav[0].click()
        w.home.analyse.emit(6)
        self.assertEqual(w.analysis.index, 6)

    def test_single_budget_saved_and_reloaded(self):
        w = self.w
        w.configure("buoy")
        w.setup.budget.setValue(1)
        w.setup.go.click()
        w.board.fast.click()
        second = ResearchWindow(self.path)
        self.addCleanup(second.deleteLater)
        self.addCleanup(second.close)
        self.assertEqual(second.latest, w.current)
        self.assertEqual(second.analysis.runs[0]["calls"], 1)
        second.history.filter.setCurrentIndex(1)
        self.assertFalse(second.history.actions[0].isEnabled())
        second.history.filter.setCurrentIndex(3)
        self.assertTrue(second.history.actions[0].isEnabled())
