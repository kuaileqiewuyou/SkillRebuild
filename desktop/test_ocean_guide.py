"""方法页的本地目录、分组与跳转。"""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from desktop.ocean_guide import SKILLS, GuidePage, development_groups, table4_metrics


class GuideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication([])

    def test_filters_and_configuration(self):
        page = GuidePage()
        page.show()
        self.addCleanup(page.close)
        self.assertTrue(page.paper.isVisible())
        self.assertFalse(page.bank.isVisible())
        page.tabs.button(1).click()
        self.assertTrue(page.bank.isVisible())
        selected = []
        page.configure.connect(selected.append)
        for i, key in enumerate(SKILLS):
            page.picker.setCurrentIndex(i)
            self.assertEqual([k for k, w in page.groups.items() if w.isVisible()], [key])
            page.setup.click()
        self.assertEqual(selected, list(SKILLS))

    def test_development_only(self):
        for skill, task in SKILLS.items():
            groups = development_groups(skill)
            inputs = [q for items in groups.values() for q in items]
            expected = [str(q) if skill != "buoy" else "、".join(map(str, q[1])) for q in task["dev"]]
            self.assertCountEqual(inputs, expected)
            self.assertEqual(len(groups), 6 if skill == "flag" else 4)

    def test_published_table_independent_of_local_batches(self):
        page = GuidePage()
        page.show()
        self.addCleanup(page.close)
        page.tabs.button(2).click()
        self.assertTrue(page.audit.isVisible())
        self.assertFalse(page.bank.isVisible())
        self.assertEqual(table4_metrics(0), ((0.3142, 0.5664), (0, 0)))
        self.assertEqual(table4_metrics(4), ((0.6286, 0.8428), (1, 1)))
        for i, (sr, u, nsr, nu) in enumerate(
            (
                (0.4000, 0.7642, 0.273, 0.716),
                (0.3714, 0.6654, 0.182, 0.358),
                (0.5428, 0.8062, 0.727, 0.868),
            )
        ):
            page.source_model.setCurrentIndex(i)
            means, norms = table4_metrics(i + 1)
            self.assertEqual(means, (sr, u))
            self.assertEqual(tuple(round(v, 3) for v in norms), (nsr, nu))
            self.assertEqual(page.norms[1][0].text(), f"{norms[1]:.4f}")
            self.assertEqual(page.norms[1][1].text(), f"{nu:.3f}")
        self.assertEqual(page.norms[1][0].text(), "0.8676")
        page.tabs.button(0).click()
        self.assertFalse(page.audit.isVisible())
