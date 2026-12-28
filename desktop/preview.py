"""Render application views offscreen for layout regression checks."""

import os
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from main import configure

configure()
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
from desktop.window import Window
from desktop import model_page, window as ui
from desktop.theme import style
from skillrebuild import model_config


def preview():
    app = QApplication([])
    for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "seguisb.ttf"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + name)
    style(app)
    output = Path(__file__).resolve().parent / ".checks"
    output.mkdir(exist_ok=True)
    # The model editor must never show credentials or service details in previews.
    model_config.CONFIG_PATH = model_page.CONFIG_PATH = ui.CONFIG_PATH = output / "preview.example.json"
    window = Window()
    window.resize(1210, 825)
    window.show()
    for view, name in [(0, "home"), (1, "models"), (2, "records"), (0, "small")]:
        if name == "small":
            window.resize(1000, 625)
            window.home.modes["full"].click()
        window.switch(view)
        app.processEvents()
        app.processEvents()
        window.grab().save(str(output / (name + ".png")))
    window.close()


if __name__ == "__main__":
    preview()
