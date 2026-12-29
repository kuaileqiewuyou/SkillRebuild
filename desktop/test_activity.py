"""UI-only checks. They operate on event dictionaries and never create an HTTP client."""
import os
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from PySide6.QtWidgets import QApplication
from skillrebuild.model_study import Plan
from desktop.activity import LiveBoard, Example
from desktop.workbench import Workbench


class ActivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.board = LiveBoard(Plan(pilot=True))
        self.board.resize(800, 565)
        self.board.show()
        self.addCleanup(self.board.close)

    def feed(self, kind, method="basic", point=1, **fields):
        self.board.receive(dict(method=method, role=method, trial=1, skill="tide", point=point,
                                kind=kind, replay=False, **fields))

    def test_can_follow_or_inspect_without_crossing_methods(self):
        b = self.board
        self.feed("target_start", question="潮位为 74")
        self.feed("target_done", answer="高位")
        self.feed("attempt_done", answer="中位")
        self.feed("write_done", analysis="重新分区", candidate="试用版", error="")
        self.feed("test_done", answer="高位")
        self.feed("decision", item=dict(decision="采用", retained="试用版", note="采用原因"))
        self.assertEqual([a.value.text() for a in b.lesson.tiles["basic"]], ["高位", "中位", "高位"])
        self.feed("target_start", point=2, question="第二题")
        self.assertEqual(b.lesson.text.toPlainText(), "试用版")
        b.latest.click()
        self.assertEqual(b.selector.currentIndex(), 1)
        self.feed("target_start", method="review", question="另一个影子")
        self.assertEqual(b.lesson.question.text(), "潮位为 74")
        b.latest.click()
        self.assertEqual(b.lesson.question.text(), "另一个影子")
        self.assertNotIn("试用版", b.lesson.text.toPlainText())
        self.feed("score_done", method="original", point=0, hits=4, total=6)
        self.assertIs(b.content.currentWidget(), b.scores)
        self.assertIn("4 / 6", b.scores.rows["original"][1].text())
        b.selector.setCurrentIndex(1)
        self.assertIs(b.content.currentWidget(), b.lesson)
        b.selector.setCurrentIndex(0)
        self.assertIs(b.content.currentWidget(), b.scores)

    def test_invalid_draft_never_looks_adopted(self):
        self.feed("target_start", question="潮位题")
        self.feed("write_done", analysis="", candidate="", error="格式错误")
        self.feed("decision", item={"decision":"不采用", "retained":"", "note":"格式错误"})
        self.assertEqual(self.board.lesson.tiles["basic"][2].value.text(), "未重做")
        self.assertIn("格式错误", self.board.lesson.why.text())
        self.assertIn("仍为空", self.board.lesson.text.toPlainText())

    def test_first_steps_and_rollback_walkthrough(self):
        home = Workbench()
        self.addCleanup(home.close)
        self.assertFalse(home.more.isChecked())
        actions = []
        home.configure.connect(lambda: actions.append("setup"))
        home.start.connect(actions.append)
        home.execute.click()
        home.set_ready(True)
        home.modes["full"].click()
        home.subject.setCurrentIndex(3)
        self.assertEqual(home.only_skill(), "buoy")
        self.assertIn("432", home.preview_text.text())
        home.execute.click()
        home.modes["pilot"].click()
        self.assertIsNone(home.only_skill())
        self.assertEqual(actions, ["setup","full"])
        sample = Example(home)
        self.addCleanup(sample.close)
        for _ in range(3):
            sample.next.click()
        self.assertEqual(sample.lesson.badge.text(), "采用")
        sample.next.click()
        self.assertEqual(sample.lesson.badge.text(), "回退")
        sample.lesson.tabs[1].click()
        self.assertIn("70", sample.lesson.text.toPlainText())
        sample.lesson.tabs[2].click()
        self.assertIn("80", sample.lesson.text.toPlainText())
