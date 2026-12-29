"""Window tests never read a user's profiles or start a real server."""

import os
import sys
import time
import unittest
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QMessageBox

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from desktop.study_setup import Profiles
from desktop.study_window import StudyWindow
from skillrebuild import model_config, study_local, study_run
from skillrebuild.study_verify import verify
from tests.test_study_engine import FakeClient


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        profiles = {
            "test": {"base_url": "https://api.example.org/v1", "key_env": "UNUSED_TEST", "model": "test-model"}
        }
        config = {"models": profiles, "agents": dict.fromkeys(model_config.ROLES, "test")}
        self.enterContext(patch.object(model_config, "read_config", return_value=config))
        self.enterContext(patch("desktop.model_page.read_config", return_value=config))
        self.enterContext(patch.object(study_local, "available", return_value=True))
        self.host = self.enterContext(
            patch.object(
                study_local, "local_profile", side_effect=lambda _: nullcontext(study_local.profile_template())
            )
        )
        self.fake = FakeClient()
        self.enterContext(
            patch.object(study_run, "StudyModels", side_effect=lambda *a, **k: nullcontext(self.fake))
        )
        self.w = StudyWindow(self.root)
        self.addCleanup(self.w.deleteLater)
        self.addCleanup(self.w.close)
        self.addCleanup(self.stop)
        self.w.show()
        self.app.processEvents()

    def stop(self):
        if self.w.worker:
            self.w.stop_requested()
            self.wait()

    def wait(self):
        end = time.monotonic() + 8
        while self.w.worker and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        self.app.processEvents()
        self.assertIsNone(self.w.worker)

    def test_flash_binding_and_no_automatic_request(self):
        config = {
            "models": {
                "main": {
                    "base_url": "https://api.deepseek.com/v1",
                    "model": "deepseek-flash",
                    "key_env": "TEST_UNUSED",
                }
            },
            "agents": dict.fromkeys(model_config.ROLES, "main"),
        }
        with patch.object(model_config, "read_config", return_value=config):
            win = StudyWindow(self.root)
            self.addCleanup(win.deleteLater)
            self.addCleanup(win.close)
            self.assertEqual(set(win.setup.bindings().values()), {"main"})
            self.assertIn("¥", win.setup.quote.text())
            with patch.object(QMessageBox, "exec", return_value=QMessageBox.No):
                win.setup.run.click()
            self.assertIsNone(win.worker)
            self.assertEqual(self.fake.calls, [])
            self.host.assert_not_called()

    def test_source_profiles_and_cost(self):
        w = self.w
        w.setup.selector.setCurrentIndex(w.setup.selector.findData("clean"))
        editor = Profiles()
        self.addCleanup(editor.deleteLater)
        self.assertTrue(editor.roles_card.isHidden())
        self.assertTrue(editor.check_button.isHidden())
        w.setup.models["target"].setCurrentIndex(1)
        self.assertIn("未知", w.setup.quote.text())
        for item in w.setup.price_fields["test"]:
            item.setText("1")
        self.assertIn("0.0084", w.setup.quote.text())
        with patch.object(QMessageBox, "exec", return_value=QMessageBox.No):
            w.setup.run.click()
        self.assertIsNone(w.worker)
        self.host.assert_not_called()
        self.assertEqual(self.fake.calls, [])

    def test_run_archive_and_files(self):
        w = self.w
        w.setup.selector.setCurrentIndex(w.setup.selector.findData("clean"))
        w.setup.formal.click()
        self.assertIn("702", w.setup.requests.text())
        w.setup.budget.setValue(8)
        w.setup.run.click()
        self.wait()
        self.assertTrue(w.result.isChecked())
        self.assertEqual(w.batch["status"], "completed")
        self.assertEqual(len(w.batch["usage"]), 147)
        self.assertIn("第 1 次", w.files.version.currentText())
        w.results.trial.setCurrentIndex(2)
        self.assertIn("第 3 次", w.files.version.currentText())
        self.assertTrue(w.files.editor.toPlainText())
        w.flow.click()
        w.timeline.jump(2)
        self.assertIn("目标已调用", w.timeline.detail.toPlainText())
        self.assertIn("复核通过", verify(self.root, w.batch["id"]))
        w.new.click()
        w.history_buttons[0].click()
        self.assertEqual(w.batch["status"], "completed")
        self.assertEqual(self.host.call_count, 1)

    def test_fulfillment_setup_run_and_review(self):
        w = self.w
        self.assertEqual(w.setup.task.key, "fulfillment")
        self.assertIn("174", w.setup.requests.text())
        w.setup.formal.click()
        self.assertIn("2124", w.setup.requests.text())
        self.assertEqual(w.setup.eval_repeats.value(), 3)
        w.setup.quick.click()
        w.setup.eval_repeats.setValue(2)
        self.assertIn("324", w.setup.requests.text())
        w.setup.run.click()
        self.wait()
        self.assertEqual(w.batch["status"], "completed", w.batch["error"])
        self.assertEqual(len(w.batch["usage"]), 324)
        self.assertEqual(w.files.pick.count(), 3)
        self.assertEqual(w.results.category.count(), 6)
        self.assertEqual(w.results.question.count(), 50)
        w.results.category.setCurrentIndex(2)
        self.assertEqual(w.results.question.count(), 10)
        self.assertIn("复核通过", verify(self.root, w.batch["id"]))
        w.new.click()
        w.setup.selector.setCurrentIndex(w.setup.selector.findData("clean"))
        self.assertEqual(w.setup.eval_repeats.value(), 1)
        self.assertFalse(w.setup.eval_repeats.isEnabled())
        self.assertIn("49", w.setup.requests.text())
        w.history_buttons[0].click()
        self.assertEqual(w.batch["method_version"], "2.1")
        self.assertEqual(w.files.pick.count(), 3)

    def test_pause_then_stop(self):
        w = self.w
        original = self.fake.complete

        def slow(*args, **kw):
            time.sleep(0.05)
            return original(*args, **kw)

        self.fake.complete = slow
        w.setup.run.click()
        w.pause.click()
        self.assertFalse(w.worker.running.is_set())
        w.stop.click()
        self.wait()
        self.assertEqual(w.batch["status"], "stopped")
        self.assertFalse(w.result.isEnabled())
        self.assertFalse(w.review.isVisible())
        self.assertNotIn("已完成", w.title.text())

    def test_narrow_and_custom_task(self):
        w = self.w
        w.resize(935, 615)
        w.setup.import_task(Path(__file__).resolve().parents[1] / "examples" / "study_custom")
        self.assertEqual(w.setup.task.key, "custom")
        w.setup.formal.click()
        self.assertEqual(w.setup.budget.value(), 9)
        self.app.processEvents()
        self.assertEqual(w.form.horizontalScrollBar().maximum(), 0)
        w.setup.quick.click()
        w.setup.run.click()
        self.wait()
        self.assertTrue(w.batch["custom_source"])
        self.assertFalse(w.files.isVisible())
        self.assertEqual(w.result_scroll.horizontalScrollBar().maximum(), 0)
