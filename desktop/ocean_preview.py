"""无网络、无个人配置、无真实归档的桌面自检和离屏预览。"""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def exercise(app, out=None):
    from desktop.ocean_window import ResearchWindow
    from skillrebuild import ocean_archive

    errors = []
    previous = sys.excepthook

    def on_error(kind, error, tb):
        import traceback

        errors.append("".join(traceback.format_exception(kind, error, tb)))

    def ensure(condition, error):
        if errors:
            raise RuntimeError("\n".join(errors))
        if not condition:
            raise RuntimeError(error)

    def capture(name):
        for _ in range(3):
            app.processEvents()
        ensure(True, "")
        if out:
            ensure(w.grab().save(str(out / f"{name}.png")), "截图写入失败")

    with TemporaryDirectory() as tmp:
        sys.excepthook = on_error
        try:
            w = ResearchWindow(Path(tmp))
            w.resize(1250, 835)
            w.show()
            capture("01-first")
            w.nav[1].click()
            capture("02-method")
            w.guide.select(2)
            w.guide.source_model.setCurrentIndex(2)
            capture("10-paper")
            w.guide.select(1)
            w.guide.picker.setCurrentIndex(2)
            capture("03-bank")
            w.configure("all")
            w.setup.trials.setCurrentIndex(1)
            capture("04-setup")
            w.setup.go.click()
            w.board.pause()
            ensure(w.board.process and w.stack.currentIndex() == 3, "未能启动")
            for _ in range(9):
                w.board.next.click()
            capture("05-workspace")
            w.board.fast.click()
            capture("06-done")
            ensure(
                w.current
                and len(w.current["runs"]) == 9
                and w.current == ocean_archive.load(tmp, w.current["id"]),
                "归档异常",
            )
            w.board.result.click()
            capture("07-analysis")
            w.analysis.replay_button.click()
            w.board.jump(3)
            w.board.display_tab(1)
            capture("08-replay")
            w.nav[5].click()
            capture("09-archive")
            w.history.actions[2].click()
            ensure(w.setup.key == "all" and w.setup.trials.currentData() == 3, "配置恢复异常")
            w.nav[0].click()
            capture("00-overview")
            w.resize(1000, 625)
            for i in range(6):
                w.nav[i].click()
                capture(f"small-{i}")
                ensure(w.stack.currentWidget().horizontalScrollBar().maximum() == 0, f"窄屏第 {i} 页出现水平滚动")
            w.close()
            w.deleteLater()
            app.processEvents()
        finally:
            sys.excepthook = previous


def check(app):
    import traceback

    log = Path.cwd() / "ocean-self-test.log"
    try:
        exercise(app)
        log.write_text(
            "PASS   Local ocean-method-v1   3 skills x 3 trials   archive + replay + analysis   no model calls\n",
            encoding="utf-8",
        )
        return 0
    except Exception:  # noqa: BLE001  通过磁盘日志报告打包应用自检的所有错误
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
    output = Path(__file__).resolve().parent / ".checks" / "ocean-method"
    output.mkdir(parents=True, exist_ok=True)
    exercise(app, output)
    print(output)
