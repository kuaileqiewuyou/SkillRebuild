"""No model calls or personal profile reads during packaged checks."""

import os
import sys
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def exercise(app, out=None, samples=()):
    from desktop.study_window import StudyWindow
    from skillrebuild import model_config, study_archive, study_local
    from skillrebuild.study_input import load_task
    from skillrebuild.study_tasks import TASKS

    errors = []
    old = sys.excepthook

    def fail(kind, value, tb):
        errors.append("".join(traceback.format_exception(kind, value, tb)))

    def check_ok(condition, detail):
        if errors or not condition:
            raise RuntimeError(detail + "\n" + "\n".join(errors))

    def capture(name):
        for _ in range(4):
            app.processEvents()
        check_ok(True, name)
        if out:
            check_ok(win.grab().save(str(out / (name + ".png"))), "capture")

    profiles = {"models": {}}
    if samples and set(samples[0]["models"].values()) == {"deepseek-flash"}:
        profiles = {
            "models": {
                "main": {"model": "deepseek-flash", "base_url": "https://api.deepseek.com", "key_env": ""}
            },
            "agents": dict.fromkeys(model_config.ROLES, "main"),
        }
    with (
        TemporaryDirectory() as tmp,
        patch.object(study_local, "available", return_value=True),
        patch.object(model_config, "read_config", return_value=profiles),
    ):
        sys.excepthook = fail
        try:
            for task in TASKS:
                check_ok(load_task(task).test_count == 6, "task data")
            from skillrebuild import fulfillment, study_metrics
            from skillrebuild.study_workflow import arm_order

            check_ok(
                load_task("fulfillment").test_count == 25 and len(fulfillment.dev(42)) == 120, "workflow bank"
            )
            check_ok(len(arm_order(42, 1, 1)) == 3 and study_metrics.BOOTSTRAP_SAMPLES > 0, "workflow evaluation")
            for batch in samples:
                study_archive.save(Path(tmp), batch)
            win = StudyWindow(tmp)
            win.resize(1250, 815)
            win.show()
            capture("01-setup")
            check_ok(win.setup.task.key == "fulfillment" and "174" in win.setup.requests.text(), "setup")
            win.setup.formal.click()
            check_ok("2124" in win.setup.requests.text(), "formal")
            win.resize(1250, 890)
            win.setup.more.click()
            capture("02-options")
            win.resize(1250, 815)
            win.setup.selector.setCurrentIndex(win.setup.selector.findData("table"))
            check_ok(win.setup.task.key == "table", "select task")
            if samples:
                win.history_buttons[0].click()
                capture("03-results")
                check_ok(win.batch["id"] == samples[0]["id"], "restore")
                win.flow.click()
                win.timeline.jump(1)
                capture("04-process")
                win.timeline.jump(2)
                win.files.pick.setCurrentIndex(1)
                capture("05-files")
                win.result.click()
                area = win.result_scroll.verticalScrollBar()
                area.setValue(area.maximum())
                capture("06-answers")
                if win.batch.get("task") == "fulfillment":
                    for key in ("action", "state", "behavior"):
                        win.results.part_tabs[key].click()
                        capture("trace-" + key)
                    win.results.category.setCurrentIndex(1)
                    area.setValue(0)
                    capture("task-scores")
                    win.results.category.setCurrentIndex(0)
                win.resize(935, 610)
                win.show_files.setChecked(False)
                capture("07-compact")
                check_ok(win.width() <= 940 and win.result_scroll.horizontalScrollBar().maximum() == 0, "compact")
                win.new.click()
            win.resize(935, 610)
            win.setup.selector.setCurrentIndex(0)
            win.setup.quick.click()
            win.setup.more.setChecked(False)
            capture("08-narrow")
            check_ok(win.form.horizontalScrollBar().maximum() == 0, "compact setup")
            win.close()
            win.deleteLater()
            app.processEvents()
        finally:
            sys.excepthook = old


def check(app):
    log = Path.cwd() / "study-self-test.log"
    try:
        exercise(app)
        log.write_text(
            "PASS   study workspace, datasets, budgets, compact layout, no service calls\n", encoding="utf-8"
        )
        return 0
    except Exception:  # noqa: BLE001
        log.write_text(traceback.format_exc(), encoding="utf-8")
        return 1


if __name__ == "__main__":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from main import configure

    root = configure()
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from desktop.theme import style
    from skillrebuild import study_archive

    app = QApplication([])
    for font in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "seguisb.ttf"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font)
    style(app)
    out = root / "desktop" / ".checks" / "study"
    out.mkdir(exist_ok=True, parents=True)
    exercise(app, out, [study_archive.load(root, key) for key in sys.argv[1:]])
    print(out)
