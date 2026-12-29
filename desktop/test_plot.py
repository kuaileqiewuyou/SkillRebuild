"""只使用临时构造的批次检查四组最终答对数与恢复率。"""

from datetime import datetime
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from desktop.history import Batch
from desktop.plot import ResultPlot


def fixture(folder, *, pilot=False, only=None):
    batch = Batch(
        folder, "pilot" if pilot else "full", datetime(2026, 1, 2, 3, 4), None,
        42, 12, 3, True, 22 if pilot else None, "ocean-notes-v3", only,
    )
    summary = ["技能,重复序号,题序种子,角色,总题数,答对"]
    details = ["技能,重复序号,角色,观测点,题目,匹配"]
    skills = ("tide",) if pilot else (only,) if only else ("tide", "flag", "buoy")
    count = 6 if pilot else 24
    for skill in skills:
        for trial in (1,) if pilot else (1, 2, 3):
            hits = dict(original=5, basic=4, review=5, plain=2)
            if skill == "flag":
                hits.update(plain=6)
            elif skill == "buoy":
                hits.update(plain=6 if trial == 1 else 3, basic=6, review=7)
            for role, value in hits.items():
                summary.append(f"{skill},{trial},{trial + 41},{role},{count},{value}")
                steps = [0] if role in ("original", "plain") else [0, 2] if pilot else [0, 3, 6, 9, 12]
                for point in steps:
                    n = value if point == steps[-1] else 2 + point // 6
                    for q in range(count):
                        details.append(f"{skill},{trial},{role},{point},Q{q},{int(q < n)}")
    (folder / "评分汇总.csv").write_text("\n".join(summary), encoding="utf-8-sig")
    (folder / "逐题结果.csv").write_text("\n".join(details), encoding="utf-8-sig")
    return batch


class ResultPlotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.plot = ResultPlot()
        self.plot.resize(730, 360)
        self.plot.show()
        self.app.processEvents()
        self.addCleanup(self.plot.close)

    def test_pilot_and_optional_replay(self):
        batch = fixture(self.folder, pilot=True)
        p = self.plot
        p.load(batch)
        self.assertEqual([v.text() for v in p.score_labels.values()], ["5/6", "4/6", "5/6", "2/6"])
        self.assertEqual([v.text() for v in p.values], ["66.67%", "100.00%"])
        self.assertFalse(p.replay_button.isVisible())
        (self.folder / "Skill版本.csv").write_text("技能,方法", encoding="utf-8")
        p.load(batch)
        self.assertTrue(p.replay_button.isVisible())
        replay, record = [], []
        p.replay.connect(replay.append)
        p.details.connect(record.append)
        p.replay_button.click()
        p.detail.click()
        self.assertEqual(replay, [batch])
        self.assertEqual(record, [batch])

    def test_full_and_skill_switch(self):
        p = self.plot
        p.load(fixture(self.folder))
        self.assertIn("3 次合计", p.score_title.text())
        self.assertEqual(p.score_labels["original"].text(), "15/72")
        p.skills.button(1).click()
        self.assertEqual(p.score_labels["plain"].text(), "18/72")
        self.assertIn("不适用", p.explanation.text())
        self.assertFalse(p.chart.isVisible())
        p.skills.button(2).click()
        self.assertIn("1 次", p.explanation.text())
        self.assertTrue(p.chart.isVisible())
        self.assertEqual(p.score_labels["review"].text(), "21/72")
        self.assertEqual(p.values[0].text(), "150.00%")
        self.assertEqual(p.values[1].text(), "200.00%")
        p.load(None)
        self.assertFalse(p.score_strip.isVisible() or p.detail.isVisible())
        self.assertFalse(p.curve.points)

    def test_single_skill_and_invalid_summary(self):
        batch = fixture(self.folder, only="buoy")
        p = self.plot
        p.load(batch)
        self.assertTrue(p.score_strip.isVisible())
        self.assertEqual(p.skills.button(0).text(), "浮标统计")
        self.assertFalse(p.skills.button(1).isVisible())
        path = self.folder / "评分汇总.csv"
        data = path.read_text(encoding="utf-8-sig").splitlines()
        for bad in (data[:-1], data + [data[1]], data[:-1] + [data[1]],
                    data[:-1] + ["buoy,3,44,plain,24,25"], data[:-1] + ["buoy,3,44,plain,24,5"]):
            with self.subTest(bad=bad[-1]):
                path.write_text("\n".join(bad), encoding="utf-8-sig")
                p.load(batch)
                self.assertFalse(p.score_strip.isVisible())
                self.assertIn("不一致", p.score_title.text())

    def test_no_mix_with_offline_or_missing_curve(self):
        p = self.plot
        batch = fixture(self.folder, pilot=True)
        (self.folder / "逐题结果.csv").unlink()
        (self.folder / "Skill版本.csv").write_text("技能,方法", encoding="utf-8")
        p.load(batch)
        self.assertTrue(p.score_strip.isVisible())
        self.assertFalse(p.chart.isVisible())
        self.assertIn("逐题记录不完整", p.explanation.text())
        p.load(Batch(self.folder, "offline", batch.created, None, 42, 2, 1, True, 12))
        self.assertFalse(p.score_strip.isVisible() or p.replay_button.isVisible())
        self.assertFalse(p.finals)
        self.assertTrue(all(not value.text() for value in p.score_labels.values()))


if __name__ == "__main__":
    unittest.main()
