"""离线实验工作台使用的排版、图标与控件。旧版样式保持独立。"""

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QFrame, QSizePolicy, QWidget

from .art import BLUE, PATHS, glyph, icon
from .theme import button, label, row, vbox

INK = "#132748"
FADED = "#657890"
TEAL = "#087f74"
PATHS.update(
    {
        "observe": '<circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6M7 10h6m-3-3v6"/>',
        "compare": '<path d="M6 3v11c0 5 4 5 6 5h5M6 11h5c4 0 5-2 5-5"/><circle cx="6" cy="4" r="2.3" fill="white"/><circle cx="16" cy="4" r="2.3"/><circle cx="19" cy="19" r="2.3"/>',
        "checkdoc": '<path d="M13 2H5a1 1 0 0 0-1 1v18a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1V9zM13 2v7h7M8 15l3 3 5-6"/>',
        "box": '<path d="m12 2 9 5v10l-9 5-9-5V7zm0 20V12M3 7l9 5 9-5M7.5 4.5l9 5"/>',
        "book": '<path d="M12 6Q7 3 2 5v15q5-2 10 1 5-3 10-1V5q-5-2-10 1v15"/>',
        "panel": '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="M8 4v16M12 9l4 3-4 3"/>',
        "plus": '<path d="M5 12h14m-7-7v14"/>',
        "tick": '<path d="M4 12l5 5L20 6"/>',
        "next": '<path d="M9 5l7 7-7 7"/>',
        "back": '<path d="M15 5l-7 7 7 7"/>',
        "time": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l4 2"/>',
    }
)
SYMBOLS = ("", "observe", "compare", "checkdoc", "box", "chart")
BLURBS = (
    "",
    "只看自建练习的最终答复，记录已经观察到的特征和仍然不确定的部分。",
    "并排比较预设的课堂方案。若现有例题无法区分两案，记录为未决。",
    "先复核规则表，再核对说明文件。每项选择都能追溯到对应的开发答卷。",
    "封存 SKILL.md 和 rules.json，重新读取两份文件，核对内容是否一致。",
    "全部版本封存后，统一对照无技能、重建版与原始规则在 24 道留出题上的成绩。",
)
EXTRA = """
QFrame#oceanRail { background:#102347; border:none; }
QLabel#brandText {color:#ffffff; font-size:21px; font-weight:700; font-family:'Segoe UI';}
QPushButton#oceanNav {padding:0 13px; border:none; min-height:44px; text-align:left; background:transparent; color:#cfdbef; border-radius:8px;}
QPushButton#oceanNav:hover {background:#203965;color:white;}
QPushButton#oceanNav:checked {background:#2e5fec; color:white; font-weight:600;}
QPushButton#oceanNav:focus {border:1px solid #7ba2fc;}
QFrame#card {border-radius:11px;border:1px solid #dce4f0;}
QPushButton#phase {min-height:78px;border:1px solid #e0e8f4;border-radius:9px;background:#fbfcfe;text-align:left; padding:2px 10px;}
QPushButton#phase:hover {background:#f4f7ff;border-color:#93adfb;}
QPushButton#phase:checked {background:#eef4ff;border:1px solid #84a6ff;color:#174acb;}
QPushButton#step {border:none;background:#ffffff;border-radius:7px;text-align:left;font-size:13px;padding:0 8px;min-height:42px;}
QPushButton#step:checked {background:#eaf1ff;color:#2254d6;font-weight:600;}
QPushButton#step:disabled {color:#8898ad;}
QPushButton#step:hover {background:#f2f6fd;}
QPushButton#tiny {min-height:30px;font-size:13px;padding:0 11px;border-radius:6px;}
QPlainTextEdit {background:#f7f9fc;border:1px solid #e0e8f4;border-radius:7px;padding:8px;font:13px 'Microsoft YaHei UI';selection-background-color:#285dec;}
QSlider::groove:horizontal {height:5px; background:#e3ebfc; border-radius:2px;}
QSlider::sub-page:horizontal {background:#4974ee;border-radius:2px;}
QSlider::handle:horizontal {width:13px; margin:-5px 0; border-radius:6px; background:#285dec;}
QLabel#phaseNumber {font:600 12px 'Segoe UI';color:#788aaa;}
QLabel#heading { font-size:24px; }
QLabel#section { font-size:16px; }
QLabel#value {font-size:25px;}
QPushButton#primary {padding:0 15px;}
QPushButton#primary:focus {border:1px solid #4ea8f7;}
"""


def text(s="", size=14, color=INK, weight=400, wrap=False):
    x = label(s, wrap=wrap)
    x.setStyleSheet(f"color:{color};font-size:{size}px;font-weight:{weight};")
    return x


def badge(s, fg=BLUE, bg="#edf3ff"):
    x = label(s)
    x.setStyleSheet(
        f"background:{bg};color:{fg};font-size:12px;font-weight:600;border-radius:5px;padding:4px 9px;"
    )
    x.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return x


def picture(name, color=BLUE, size=19):
    x = label()
    x.setPixmap(glyph(name, color, size))
    return x


def slab(fill="#f4f7fd", pad=12, gap=6):
    panel = QFrame()
    panel.setObjectName("tinted")
    panel.setStyleSheet(f"QFrame#tinted {{background:{fill};border-radius:8px;}}")
    return panel, vbox(panel, pad, gap)


def clear(box):
    while box.count():
        elt = box.takeAt(0)
        if elt.widget():
            elt.widget().hide()
            elt.widget().deleteLater()
        elif elt.layout():
            clear(elt.layout())


def stretch_button(title, slot, kind=""):
    b = button(title, slot, kind)
    b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    return b


def set_symbol(b, symbol, color=BLUE, size=18):
    b.setIcon(icon(symbol, color, size))
    b.setIconSize(QSize(size, size))


def horizontal():
    widget = QWidget()
    box = row()
    box.setContentsMargins(0, 0, 0, 0)
    widget.setLayout(box)
    return widget, box
