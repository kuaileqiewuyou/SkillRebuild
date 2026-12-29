"""Interaction checks for the default assistant, with an isolated archive per test."""

import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QInputMethodEvent, QKeyEvent
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from desktop.chat_window import ChatWindow
from skillrebuild.ocean_archive import list_batches


class ChatWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.w = ChatWindow(self.root)
        self.addCleanup(self.w.deleteLater)
        self.addCleanup(self.w.close)
        self.w.show()
        self.app.processEvents()

    def press_enter(self, modifiers=Qt.NoModifier):
        key = QKeyEvent(QEvent.KeyPress, Qt.Key_Return, modifiers, "\r")
        self.app.sendEvent(self.w.composer.input, key)

    def action(self, name):
        return next(b for b in self.w.messages.findChildren(QPushButton) if b.text() == name and b.isVisible())

    def test_chinese_preedit_and_multiline(self):
        w = self.w
        field = w.composer.input
        field.setPlainText("运行潮位分区")
        self.app.sendEvent(field, QInputMethodEvent("pao", []))
        self.press_enter()
        self.assertFalse(w.conversation)
        self.app.sendEvent(field, QInputMethodEvent("", []))
        self.press_enter(Qt.ShiftModifier)
        self.assertIn("\n", field.toPlainText())
        self.assertFalse(w.conversation)
        self.press_enter()
        self.assertTrue(w.runner)
        self.assertFalse(field.toPlainText())
        self.assertTrue(field.isReadOnly())
        w.composer.send.click()
        self.assertFalse(field.isReadOnly())
        self.assertFalse(w.runner)
        self.assertEqual(list_batches(self.root), [])

    def test_followup_stays_on_selected_trial_and_no_rerun(self):
        w = self.w
        w.ask("把三项都跑三次")
        w.fast()
        w.ask("第2次旗语的成绩")
        self.assertIn("20/24", w.conversation[-1][1])
        w.ask("这次错在哪")
        self.assertIn("共错 4 题", w.conversation[-1][1])
        w.ask("恢复率怎么算")
        self.assertIn("旗语译码第 2 次", w.conversation[-1][1])
        self.assertEqual(len(list_batches(self.root)), 1)
        w.ask("能不能跑潮位分区")
        self.assertIsNone(w.runner)
        w.fresh.click()
        self.assertIsNone(w.batch)
        self.assertTrue(w.greeting.isVisible())
        w.history_buttons[0].click()
        self.assertEqual(len(w.batch["runs"]), 9)
        self.assertIn("继续", w.composer.input.placeholderText())

    def test_ambiguous_run_preserves_parameters_and_repeat(self):
        w = self.w
        w.ask("运行，预算 5，种子 100，重复三次")
        self.assertIsNone(w.runner)
        self.app.processEvents()
        self.action("旗语译码").click()
        w.fast()
        for key, expected in (("budget", 5), ("seed", 100), ("trials", 3), ("skills", ["flag"])):
            self.assertEqual(w.batch[key], expected)
        w.ask("再跑一次")
        self.assertEqual(w.params, {"budget": 5, "seed": 100, "trials": 3, "skills": ["flag"]})
        w.cancel()
        self.assertEqual(len(list_batches(self.root)), 1)

    def test_earlier_action_and_sidebar_match(self):
        w = self.w
        w.starters[0].click()
        w.skip.click()
        self.app.processEvents()
        first = self.action("看错题")
        w.ask("运行浮标")
        w.fast()
        self.assertIn("浮标", w.header.text())
        first.click()
        self.assertIn("潮位", w.header.text())
        self.assertIn("读数 29", w.conversation[-1][1])
        self.assertEqual([b.isChecked() for b in w.history_buttons], [False, True])

    def test_narrow_window_and_long_prompt(self):
        w = self.w
        w.resize(660, 510)
        w.composer.options.click()
        self.app.processEvents()
        self.assertFalse(w.rail.isVisible())
        self.assertTrue(w.composer.prefs.isVisible())
        self.assertEqual(w.width(), 660)
        w.ask("如何运行潮位分区？" * 20)
        self.app.processEvents()
        self.assertIsNone(w.runner)
        self.assertTrue(w.messages.findChild(QLabel, "chatUser").wordWrap())
        self.assertEqual(w.scroller.horizontalScrollBar().maximum(), 0)
        w.compact_new.click()
        self.assertFalse(w.conversation)
        w.resize(1000, 670)
        self.assertTrue(w.rail.isVisible())

    def test_save_failure_retains_current_results(self):
        w = self.w
        w.starters[0].click()
        with patch("desktop.chat_window.ocean_archive.save", side_effect=OSError):
            w.fast()
        self.assertIn("保存失败", w.conversation[-1][1])
        w.ask("看错题")
        self.assertIn("读数 29", w.conversation[-1][1])
        self.assertEqual(list_batches(self.root), [])
