from pathlib import Path
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QPalette, QFont
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QScrollArea
from .art import BLUE, NAVY, MUTED, icon

STYLE = """
QWidget { color:#182842; font-size:14px; }
QWidget#surface, QMainWindow, QScrollArea > QWidget > QWidget {background:#F5F7FB;}
QFrame#rail { background:#ffffff; border-right:1px solid #e2e8f2; }
QFrame#card { background:white; border:1px solid #e0e6f0; border-radius:14px; }
QLabel { background:transparent; border:none; }
QLabel#heading {font-size:25px; font-weight:700; color:#12213D;}
QLabel#wordmark {font-family:"Segoe UI"; font-size:20px; font-weight:700; color:#102346;}
QLabel#section {font-size:17px; font-weight:700;}
QLabel#muted {font-size:13px; color:#62748e;}
QLabel#small {font-size:12px; color:#73839b;}
QLabel#tag {font-size:12px; color:#285dec; background:#eef4ff; border-radius:5px; padding:3px 9px;}
QLabel#value {font-family:"Segoe UI"; font-size:23px; font-weight:600;}
QPushButton {background:white; color:#344969; border:1px solid #d6dfec; padding:0 15px;
             min-height:36px; border-radius:8px; font-weight:500;}
QPushButton:hover {color:#234fce; background:#f3f7ff; border-color:#94b1f8;}
QPushButton:pressed {background:#e8effc;}
QPushButton:disabled {background:#f2f5f9; color:#98a4b5; border-color:#e4e9f0;}
QPushButton:focus {border:1px solid #7498ff;}
QPushButton#primary {background:#285dec; border:1px solid #285dec; color:#fff; font-weight:600; padding:0 19px;}
QPushButton#primary:hover {background:#144adb; border-color:#144adb;}
QPushButton#primary:pressed {background:#123eb6;}
QPushButton#primary:disabled {background:#aac1f8; border-color:#aac1f8;}
QPushButton#link {color:#285dec; background:transparent; border:0; padding:0 5px; min-height:28px;}
QPushButton#link:hover {background:#eff4ff;}
QPushButton#nav {padding:0 15px; border:0; text-align:left; color:#52637e; font-size:15px;
                   font-weight:500; min-height:45px; border-radius:9px;}
QPushButton#nav:hover {background:#f4f7fd;}
QPushButton#nav:checked {background:#eaf0ff; color:#2156df; font-weight:600;}
QPushButton#mode {background:white; border:1px solid #dce3ee; border-radius:10px; padding:0; min-height:78px;}
QPushButton#mode:hover {background:#f9fbff; border-color:#8daffb;}
QPushButton#mode:checked {background:#f2f6ff; border:2px solid #376cf1;}
QPushButton#tab {border:none; min-height:29px; padding:0 12px; border-radius:6px; font-size:13px; color:#5d708d;}
QPushButton#tab:checked {background:#eaf1ff; color:#2155df; font-weight:600;}
QLineEdit,QComboBox,QSpinBox {background:white; border:1px solid #d6dfeb; border-radius:7px; padding:0 10px;
                               min-height:36px; selection-background-color:#285dec;}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus {border:1px solid #4c7df0;}
QLineEdit:disabled,QComboBox:disabled,QSpinBox:disabled {background:#f4f6fa; color:#75859b; border-color:#e1e6ef;}
QComboBox::drop-down {width:32px; border:none;}
QComboBox::down-arrow {image:url("@assets/down.svg"); width:13px; height:13px;}
QSpinBox::up-button,QSpinBox::down-button {width:30px; border:0; background:transparent;}
QSpinBox::up-button {subcontrol-position:top right; subcontrol-origin:padding;}
QSpinBox::down-button {subcontrol-position:bottom right; subcontrol-origin:padding;}
QSpinBox::up-arrow {image:url("@assets/up.svg"); width:11px; height:11px;}
QSpinBox::down-arrow {image:url("@assets/down.svg"); width:11px; height:11px;}
QSpinBox::up-button:hover,QSpinBox::down-button:hover {background:#e7f0ff;}
QComboBox QAbstractItemView {background:white; border:1px solid #dde4ee; padding:4px; selection-background-color:#eaf1ff; selection-color:#2155df;}
QComboBox QAbstractItemView::item {min-height:28px;}
QScrollArea { border:0; background:transparent; }
QScrollBar:vertical {width:10px; background:transparent;}
QScrollBar::handle:vertical {background:#ced7e5; border-radius:4px; min-height:32px; margin:0 1px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
QTableView {border:1px solid #e2e8f2; border-radius:7px; gridline-color:#e8edf4; background:white;
            alternate-background-color:#f7f9fd; selection-background-color:#eaf1ff; selection-color:#204ec4; outline:none; font-size:13px;}
QHeaderView::section {border:none; border-bottom:1px solid #e2e8f2; background:#f4f7fc; color:#566984; padding:8px; font-size:13px; font-weight:600;}
QTableCornerButton::section {background:#f4f7fc; border:0;}
QFrame#divider {background:#e8edf5; border:0;}
QProgressBar {background:#e6edff; border:none; border-radius:4px; min-height:8px; max-height:8px;}
QProgressBar::chunk {background:#285dec; border-radius:4px;}
QToolTip {border:1px solid #dde4ee; padding:6px; background:white; color:#182842;}
QDialog {background:#fff;}
"""


def style(app):
    app.setStyle("Fusion")
    palette = app.style().standardPalette()
    for role, value in (
        (QPalette.Window, "#ffffff"),
        (QPalette.Text, NAVY),
        (QPalette.WindowText, NAVY),
        (QPalette.Base, "#ffffff"),
        (QPalette.Button, "#ffffff"),
        (QPalette.Highlight, BLUE),
        (QPalette.PlaceholderText, "#92a1b6"),
        (QPalette.ButtonText, NAVY),
    ):
        palette.setColor(role, QColor(value))
    app.setPalette(palette)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(STYLE.replace("@assets", Path(__file__).parent.as_posix()))


def label(text="", kind="", wrap=False):
    obj = QLabel(text, objectName=kind)
    obj.setTextFormat(Qt.PlainText)
    obj.setWordWrap(wrap)
    return obj


def button(title, slot=None, kind="", symbol=None, color=None):
    b = QPushButton(title, objectName=kind)
    if symbol:
        b.setIcon(icon(symbol, color or ("white" if kind == "primary" else MUTED), 18))
        b.setIconSize(QSize(18, 18))
    b.setCursor(Qt.PointingHandCursor)
    if slot:
        b.clicked.connect(slot)
    return b


def vbox(parent, margin=0, gap=0):
    box = QVBoxLayout(parent)
    box.setContentsMargins(margin, margin, margin, margin)
    box.setSpacing(gap)
    return box


def row(gap=10):
    box = QHBoxLayout()
    box.setSpacing(gap)
    return box


def card(pad=22, gap=15):
    body = QFrame(objectName="card")
    return body, vbox(body, pad, gap)


def scroll(widget):
    area = QScrollArea()
    area.setFrameShape(QFrame.NoFrame)
    area.setWidgetResizable(True)
    area.setWidget(widget)
    return area


def divider(vertical=False):
    line = QFrame(objectName="divider")
    if vertical:
        line.setFixedWidth(1)
    else:
        line.setFixedHeight(1)
    return line
