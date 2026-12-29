"""离屏检查模型编辑器。只使用临时配置和模拟凭据。"""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox

PROJECT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PROJECT), str(PROJECT / "src")]
from desktop import model_page
from skillrebuild import credentials, model_config as config


class ModelPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "models.local.json"
        self.enterContext(patch.object(config, "CONFIG_PATH", path))
        self.enterContext(patch.object(model_page, "CONFIG_PATH", path))
        self.store = self.enterContext(patch.object(credentials, "store"))
        self.remove = self.enterContext(patch.object(credentials, "remove"))
        self.enterContext(patch.object(credentials, "load", side_effect=AssertionError("不应读取凭据")))
        self.enterContext(patch.object(QMessageBox, "warning", side_effect=AssertionError("意外弹窗")))
        self.panel = panel = model_page.ModelPage()
        panel.resize(735, 520)
        panel.show()
        self.app.processEvents()
        self.addCleanup(panel.close)

    def add_second(self):
        self.panel.fields["model"].setText("first-id")
        with patch.object(QInputDialog, "getText", return_value=("second", True)):
            self.panel._add()
        self.panel.fields["model"].setText("second-id")

    def test_one_model_needs_no_assignment(self):
        panel = self.panel
        self.assertFalse(panel.is_dirty())
        self.assertFalse(panel.role_details.isVisible() or panel.picker.isVisible())
        self.assertEqual(set(panel.roles), set(config.ROLES))
        panel.role_toggle.click()
        self.assertTrue(panel.role_details.isVisible())
        self.assertTrue(all(not box.isVisible() for box in panel.roles.values()))
        self.assertFalse(panel.is_dirty())
        panel.fields["model"].setText("only-id")
        called = []
        panel.checkRequested.connect(lambda: called.append(True))
        panel.check_button.click()
        self.assertEqual(called, [True])
        self.assertEqual(set(config.read_config()["agents"].values()), {"main"})

    def test_assigned_models_survive_collapse_save_and_reload(self):
        self.add_second()
        panel = self.panel
        self.assertTrue(panel.picker.isVisible() and panel.role_details.isVisible())
        self.assertTrue(all(box.isVisible() for box in panel.roles.values()))
        panel.roles["review"].setCurrentText("second")
        panel.role_toggle.click()
        self.assertFalse(panel.role_details.isVisible())
        self.assertTrue(panel.save())
        self.assertEqual(config.read_config()["agents"]["review"], "second")
        panel._load()
        self.assertTrue(panel.role_details.isVisible())
        self.assertEqual(panel.roles["basic"].currentText(), "main")
        self.assertEqual(panel.roles["review"].currentText(), "second")
        self.assertFalse(panel.is_dirty())
        panel.picker.setCurrentText("second")
        panel.share_button.click()
        self.assertTrue(panel.save())
        panel._load()
        self.assertEqual(panel.picker.currentText(), "second")
        self.assertFalse(panel.role_details.isVisible())
        self.assertEqual(set(config.read_config()["agents"].values()), {"second"})
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            panel._remove()
        self.assertTrue(panel.save())
        self.assertFalse(panel.picker.isVisible())
        self.assertEqual(set(config.read_config()["agents"].values()), {"main"})

    def test_secret_and_environment_modes_remain_separate(self):
        panel = self.panel
        token = panel.fields["api_key"]
        self.assertEqual(token.echoMode(), QLineEdit.EchoMode.Password)
        token.setText("fixture-secret")
        self.add_second()
        self.assertFalse(token.text())
        panel.change_mode.click()
        panel.env_field.setText("FIXTURE_ENV")
        self.assertTrue(panel.save())
        self.store.assert_called_once()
        self.assertNotIn("fixture-secret", config.CONFIG_PATH.read_text(encoding="utf-8"))
        panel.picker.setCurrentText("main")
        self.assertTrue(token.isVisible() and not token.text())
        self.assertIn("已保存", token.placeholderText())
        panel.clear_key.click()
        self.assertTrue(panel.save())
        self.remove.assert_called_once()
        self.assertEqual(config.read_config()["models"]["second"]["key_env"], "FIXTURE_ENV")


if __name__ == "__main__":
    unittest.main()
