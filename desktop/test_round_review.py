"""学习回放只读测试，使用离屏界面和临时生成的两张记录表。"""
import csv
from datetime import datetime
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QWidget

from desktop.history import Batch
from desktop.records import Records, SkillVersions
from desktop.theme import style


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() == "offscreen":
            for font in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "seguisb.ttf"):
                QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font)
        style(cls.app)

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.batch = Batch(self.root, "full", datetime.now(), None, 42, 2, 1, True, 8,
                           "ocean-notes-v3", "tide")
        self.parent = QWidget()
        self.parent.resize(850, 610)
        self.addCleanup(self.parent.close)
        self.write("Skill版本", "技能 重复序号 方法 目标调用 差异说明 候选Skill 决策 保留Skill 失败类型 决策依据", [
            ("tide", 1, "basic", 1, "第一轮", "规则一", "采用", "规则一", "无", "原因一"),
            ("tide", 1, "basic", 2, "第二轮", "规则二", "不采用", "规则一", "无", "原因二"),
            ("tide", 1, "review", 1, "<b>本轮</b>", "<b>规则</b>", "采用", "规则三", "无", "原因三"),
            ("tide", 1, "review", 2, "原样", "规则三", "保持", "规则三", "无", "原因四"),
        ])
        self.columns = "技能 重复序号 方法 目标调用 开发题 目标输出 修改前 候选 决策后"
        self.dev = [
            ("tide", 1, "review", 1, "<b>问题</b>", "高位", "低位", "高位", "高位"),
            ("tide", 1, "basic", 2, "第 2 题", "低位", "高位", "中位", "高位"),
            ("tide", 1, "basic", 1, "第 1 题", "中位", "低位", "中位", "中位"),
            ("tide", 1, "review", 2, "另一轮", "中位", "低位", "低位", "低位"),
            ("flag", 1, "basic", 2, "不同技能", "", "", "", ""),
            ("tide", 2, "basic", 2, "不同题序", "", "", "", ""),
        ]

    def write(self, stem, columns, rows):
        with (self.root / (stem + ".csv")).open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.writer(stream)
            writer.writerow(columns.split())
            writer.writerows(rows)

    def show_dialog(self):
        dialog = SkillVersions(self.parent, self.batch)
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_exact_join_and_switch_between_shadows_at_same_point(self):
        self.write("开发记录", self.columns, self.dev)
        view = self.show_dialog()
        self.assertLessEqual(view.width(), self.parent.width())
        self.assertEqual(view.question.text(), "第 2 题")
        self.assertEqual([v.text() for _, _, v in view.answers.values()], ["低位", "高位", "中位", "高位"])
        self.assertEqual(view.reason.text(), "原因二")
        self.assertEqual(view.candidate.toPlainText(), "规则二")
        self.assertEqual(view.kept.toPlainText(), "规则一")
        view.previous.click()
        self.assertEqual(view.question.text(), "第 1 题")
        view.swap.click()
        self.assertEqual(view.round.currentIndex(), 0)
        self.assertEqual(view.question.textFormat(), Qt.PlainText)
        self.assertEqual(view.question.text(), "<b>问题</b>")
        self.assertEqual(view.answers["目标输出"][2].text(), "高位")
        self.assertEqual(view.candidate.toPlainText(), "<b>规则</b>")
        view.next.click()
        self.assertEqual(view.answers["候选"][2].text(), "未试用")

    def test_older_batch_without_development_log(self):
        view = self.show_dialog()
        self.assertTrue(view.answer_grid.isHidden())
        self.assertEqual(view.kept.toPlainText(), "规则一")

    def test_duplicate_and_unmatched_rows_do_not_display_an_answer(self):
        self.write("开发记录", self.columns, [*self.dev[1:], self.dev[1]])
        view = self.show_dialog()
        self.assertTrue(view.answer_grid.isHidden())
        view.previous.click()
        self.assertFalse(view.answer_grid.isHidden())
        view.swap.click()
        self.assertTrue(view.answer_grid.isHidden())

    def test_single_skill_filter_and_empty_state(self):
        pane = Records()
        self.addCleanup(pane.close)
        pane.load([])
        self.assertFalse(pane.empty.isHidden())
        pane.load([self.batch])
        pane.filter.setCurrentText("单项实验")
        self.assertEqual(pane.table.rowCount(), 1)
        self.assertFalse(pane.skill_button.isHidden())
        pane.filter.setCurrentText("完整实验")
        self.assertEqual(pane.table.rowCount(), 0)
        self.assertFalse(pane.empty.isHidden())


if __name__ == "__main__":
    unittest.main()
