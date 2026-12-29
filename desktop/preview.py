"""Render desktop views offline. Only temporary sample data are visible."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from main import configure

configure()
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
from desktop.window import Window
from desktop import model_page, window as ui
from desktop.activity import Example
from desktop.dialogs import Running, Confirm
from desktop.theme import style
from skillrebuild import model_config


def preview():
    app = QApplication([])
    for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "seguisb.ttf"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + name)
    style(app)
    output = Path(__file__).resolve().parent / ".checks"
    output.mkdir(exist_ok=True)

    def capture(widget, name):
        widget.show()
        app.processEvents()
        app.processEvents()
        widget.grab().save(str(output / (name + ".png")))

    with TemporaryDirectory() as temp:
        ui.ROOT = Path(temp)
        model_config.CONFIG_PATH = model_page.CONFIG_PATH = ui.CONFIG_PATH = ui.ROOT / "preview.json"
        window = Window()
        window.resize(1210, 825)
        capture(window, "welcome")
        window.switch(1)
        capture(window, "models")
        window.models.fields["model"].setText("example-local")
        assert window.models.save()
        window.switch(2)
        capture(window, "records")
        window.switch(0)
        capture(window, "home")
        example = Example(window)
        example.show_step(3)
        capture(example, "example")
        example.switcher.setCurrentIndex(1)
        capture(example, "example-b")
        example.close()
        config = model_config.read_config()
        confirm = Confirm(window, "pilot", config, window.home.params(), False)
        capture(confirm, "confirm")
        confirm.close()
        live = Running(window, ("pilot", config, {}, *window.home.params(), False))
        base = dict(skill="tide", trial=1, method="basic", role="basic", point=1, replay=False)
        for kind, content in (
            ("target_start", {"question":"测站的潮位读数为 74，应归入哪个区间？"}),
            ("target_done", {"answer":"高位"}),
            ("attempt_done", {"answer":"中位"}),
            ("write_done", {"analysis":"原先把 74 归入中位，试着将高位起点调低。", "error":"",
                            "candidate":"尝试将 70 及以上的读数标为高位。其余区间还需要更多例题来判断。"}),
            ("test_start", {}),
        ):
            live.update_activity(dict(base, kind=kind, **content))
        live.detail.setText("模拟界面示例，未调用模型")
        capture(live, "live")
        live.update_activity(dict(base, kind="test_done", answer="高位"))
        live.update_activity(dict(base, kind="decision", item={
            "decision": "采用", "note": "新规则通过本题。", "retained": live.board.state["candidate"]}))
        for role, point, hits in (("original", 0, 5), ("plain", 0, 2), ("basic", 2, 4), ("review", 2, None)):
            event = dict(base, role=role, method=role, point=point, kind="score_start", total=6)
            live.update_activity(event)
            if hits is not None:
                live.update_activity(dict(event, kind="score_done", hits=hits))
        capture(live, "scoring")
        live.close()
        window.home.modes["full"].click()
        window.home.subject.setCurrentIndex(2)
        window.resize(1000, 625)
        capture(window, "small")
        window.home.more.click()
        capture(window, "advanced")
        window.close()


if __name__ == "__main__":
    preview()
