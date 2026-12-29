"""Exercise the conversation entry point in an isolated, offscreen application."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def exercise(app, out=None):
    from desktop.chat_window import ChatWindow
    from skillrebuild import ocean_archive
    from skillrebuild.ocean_method import build_batch

    errors = []
    old_hook = sys.excepthook

    def catch(kind, error, tb):
        import traceback

        errors.append("".join(traceback.format_exception(kind, error, tb)))

    def ensure(condition, message):
        if errors:
            raise RuntimeError("\n".join(errors))
        if not condition:
            raise RuntimeError(message)

    def capture(name, widget=None):
        for _ in range(4):
            app.processEvents()
        ensure(True, "")
        if out:
            ensure((widget or w).grab().save(str(out / f"{name}.png")), "preview not saved")

    with TemporaryDirectory() as root:
        sys.excepthook = catch
        try:
            ocean_archive.save(Path(root), build_batch(trials=3))
            w = ChatWindow(root)
            w.resize(1160, 764)
            w.show()
            capture("01-home")
            w.starters[0].click()
            w.timer.stop()
            ensure(w.runner, "tide starter")
            for _ in range(8):
                w.step()
            capture("02-running")
            w.fast()
            capture("03-finished")
            ensure(not w.runner and w.batch and w.batch["runs"][0]["skill"] == "tide", "completed run")
            w.composer.input.setPlainText("这次错在哪？")
            w.composer.send.click()
            capture("04-review")
            ensure("29" in w.conversation[-1][1] and "72" in w.conversation[-1][1], "query saved answers")
            w.ask("恢复率怎么算？")
            capture("05-question")
            ensure(len(ocean_archive.list_batches(root)) == 2, "query should not run the experiment")
            w.detail("analyse", w.batch)
            capture("06-detail", w.advanced)
            w.advanced.close()
            w.history_buttons[-1].click()
            capture("07-history")
            ensure(w.batch and len(w.batch["runs"]) == 9, "restore history")
            w.fresh.click()
            w.collapse.click()
            w.composer.options.click()
            w.composer.trials.setCurrentIndex(1)
            capture("08-options")
            w.resize(680, 550)
            w.composer.options.click()
            capture("09-small")
            ensure(w.width() <= 680, "small screen width")
            w.starters[-1].click()
            ensure(w.runner, "all skills")
            w.composer.send.click()
            ensure(not w.runner and len(ocean_archive.list_batches(root)) == 2, "cancel leaves no archive")
            w.close()
            w.deleteLater()
            app.processEvents()
        finally:
            sys.excepthook = old_hook


def check(app):
    import traceback

    log = Path.cwd() / "chat-self-test.log"
    try:
        exercise(app)
        log.write_text(
            "PASS   local chat, evidence, history, settings, compact layout, stop, research view\n",
            encoding="utf-8",
        )
        return 0
    except Exception:  # noqa: BLE001
        log.write_text(traceback.format_exc(), encoding="utf-8")
        return 1


if __name__ == "__main__":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from main import configure

    configure()
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from desktop.theme import style

    app = QApplication([])
    for font in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "seguisb.ttf"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font)
    style(app)
    output = Path(__file__).resolve().parent / ".checks" / "chat"
    output.mkdir(parents=True, exist_ok=True)
    exercise(app, output)
    print(output)
