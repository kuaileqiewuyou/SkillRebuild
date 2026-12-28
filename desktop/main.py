"""Entry point for both source and packaged Windows editions."""

from pathlib import Path
import os
import sys

for key in ("LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING", "LANGSMITH_TRACING_V2"):
    os.environ[key] = "false"


def configure():
    if not getattr(sys, "frozen", False):
        root = Path(__file__).resolve().parents[1]
        sys.path[:0] = [str(root), str(root / "src")]
    else:
        # Use bundled read-only resources, write only alongside the project / portable app.
        from skillrebuild import paths

        executable = Path(sys.executable).resolve().parent
        root = next(
            (
                p
                for p in executable.parents[:3]
                if (p / "src" / "skillrebuild" / "paths.py").is_file() and (p / "run_lab.py").is_file()
            ),
            executable,
        )
        assets = Path(sys._MEIPASS)
        paths.ROOT = root
        paths.DATASETS = assets / "datasets"
        paths.CONFIGS = assets / "configs"
        paths.TEMPLATES = assets / "templates"
    return root


def main():
    root = configure()
    from PySide6.QtCore import QLockFile, QLibraryInfo, QTranslator
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication, QMessageBox
    from desktop.theme import style

    app = QApplication([sys.argv[0]])
    app.setApplicationName("SkillRebuild")
    if app.platformName() == "offscreen":
        for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "seguisb.ttf"):
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + name)
    style(app)
    translator = QTranslator()
    if translator.load("qtbase_zh_CN", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    if sys.argv[1:] == ["--self-test"]:
        from desktop.selftest import check

        return check(app)
    lock = QLockFile(str(root / ".skillrebuild-agents.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(
            None, "SkillRebuild", "应用已在运行，或当前目录不可写。请检查任务栏和项目目录。"
        )
        return 1
    from desktop.window import Window

    window = Window()
    window.show()
    try:
        return app.exec()
    finally:
        lock.unlock()


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    sys.exit(main())
