"""Minimal controls for the local experiment conversation."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QPlainTextEdit,
    QSizePolicy,
    QSpinBox,
    QWidget,
)

from .art import PATHS, icon, render
from .theme import button, label, row, vbox

BLUE = "#245ae0"
INK = "#19243a"
MUTED = "#68758b"
PATHS.update(
    {
        "rail-toggle": '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/>',
        "compose": '<path d="M12 4H5q-2 0-2 2v13q0 2 2 2h13q2 0 2-2v-7M10 10l8-8 4 4-8 8-5 1Z"/>',
        "go": '<path d="M12 20V4m-7 7 7-7 7 7" stroke-width="2.3"/>',
        "halt": '<rect x="6" y="6" width="12" height="12" rx="2" fill="white" stroke="none"/>',
        "external": '<path d="M8 5H5c-1 0-2 .9-2 2v12c0 1 .9 2 2 2h12c1 0 2-1 2-2v-3M14 3h7v7m0-7L10 14"/>',
        "tides": '<path d="M2.5 7q2.4-3.4 6.4 0t6.4 0q3.6-3 6 0M2.5 12q2.4-3.4 6.4 0t6.4 0q3.6-3 6 0M2.5 17q2.4-3.4 6.4 0t6.4 0q3.6-3 6 0"/>',
        "flag-code": '<path d="M5 22V4m0 0c6-4 9 4 15 0v11c-6 4-9-4-15 0"/>',
        "buoy-data": '<path d="M4 18v-6m5 6V6m6 12v-4m5 4V4" stroke-width="2.4"/>',
        "chat-line": '<path d="M6 18H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-8l-5 3z"/>',
        "copy-chat": '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M15 6V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h1"/>',
        "tools-chat": '<path d="M3 7h4m5 0h9M3 17h10m5 0h3"/><circle cx="9.5" cy="7" r="2.5"/><circle cx="15.5" cy="17" r="2.5"/>',
    }
)

# Original line mark for the welcome page.
WAVE = """<defs>
<linearGradient id="a" x1="0" x2="1" y1="0.3" y2="0.7">
<stop stop-color="#5470ed"/><stop offset=".55" stop-color="#2262ea"/><stop offset="1" stop-color="#12afa8"/>
</linearGradient></defs>
<g fill="none" stroke="url(#a)" stroke-width="6.1" stroke-linecap="round">
<path d="M6 29Q16 29 25 16T44 16Q53 30 64 15"/>
<path d="M13 38Q22 38 31 26T50 26Q58 36 70 25"/>
</g>"""

STYLE = """
QWidget#chatRoot, QFrame#chatFeed, QWidget#chatPaper, QScrollArea#feedScroll > QWidget > QWidget { background:#fff; }
QFrame#chatRail, QWidget#chatRailBody, QScrollArea#railScroll > QWidget > QWidget { background:#f6f7fa; }
QFrame#chatRail { border-right: 1px solid #edf0f5; }
QPushButton#chatBare, QPushButton#chatNav, QPushButton#chatTool, QPushButton#chatHistory, QPushButton#chatLink {
  min-height:32px; background:transparent; border:0; padding:0 9px; border-radius:8px; color:#526179; font-size:13px;
}
QPushButton#chatBare {min-width:32px;max-width:32px;padding:0;}
QPushButton#chatNav, QPushButton#chatHistory {text-align:left;min-height:38px;font-size:14px;color:#344057;padding:0 11px;}
QPushButton#chatNav:hover, QPushButton#chatHistory:hover {background:#ebeff6;}
QPushButton#chatHistory:checked {background:#e5ebf8;color:#244889;font-weight:600;}
QPushButton#chatNew {text-align:left;border:1px solid #dce2eb; border-radius:10px;min-height:40px;
  background:#fff;color:#263753;font-size:14px;font-weight:600;padding:0 12px;}
QPushButton#chatNew:hover {background:#f2f6ff;border-color:#b6c7f5;}
QPushButton#chatTool:hover, QPushButton#chatBare:hover, QPushButton#chatLink:hover {background:#eff3fa;color:#204fbc;}
QPushButton#chatTool:checked {background:#edf3ff; color:#255bc6;}
QPushButton#chatChip {background:#fff; color:#394960; border:1px solid #e2e7ee; min-height:36px;
                      border-radius:18px; padding:0 14px;font-size:13px;}
QPushButton#chatChip:hover {border:1px solid #abc0f7; color:#144ac5;background:#f8fbff;}
QPushButton#chatBare:disabled,QPushButton#chatNew:disabled,QPushButton#chatHistory:disabled,
QPushButton#chatChip:disabled,QPushButton#chatNav:disabled,QPushButton#chatTool:disabled {color:#a2abbd;}
QPushButton#chatSend {min-height:36px;max-height:36px;min-width:36px;max-width:36px;
                      border-radius:18px; padding:0; border:none; background:#2156de;}
QPushButton#chatSend:hover {background:#1246c3;}
QPushButton#chatSend:disabled {background:#b8c8e9;}
QPushButton#chatLink {font-size:13px;min-height:30px;padding:0 8px;color:#365c9f;}
QFrame#composeBox {background:white;border:1px solid #d9e0ec;border-radius:21px;}
QFrame#composeBox[active="true"] {border:1px solid #abc2fa;}
QPlainTextEdit#chatInput {background:white; border:none; padding:0; font-size:16px;color:#142038;
                           selection-background-color:#285dec;selection-color:white;}
QFrame#chatPrefs {border-top:1px solid #e8edf5;background:white;}
QFrame#chatPrefs QSpinBox,QFrame#chatPrefs QComboBox { min-height:30px; font-size:13px; }
QLabel#chatHint {font-size:12px;color:#8591a5;}
QLabel#chatUser {background:#edf2fc;color:#1a3055;padding:11px 16px;border-radius:16px;font-size:15px;}
QLabel#chatMessage {color:#22324a;font-size:15px;}
QFrame#chatProgress {background:#f6f8fc; border-radius:11px; border:1px solid #e7ecf5;}
QProgressBar#chatLine {background:#e3e9f3; min-height:4px; max-height:4px; border-radius:2px;}
QProgressBar#chatLine::chunk {background:#3568e2;border-radius:2px;}
"""


def txt(s, size=14, color=INK, weight=400, wrap=False):
    x = label(s, wrap=wrap)
    x.setStyleSheet(f"font-size:{size}px;color:{color};font-weight:{weight};")
    return x


def glyph_button(s, name, action, kind="chatTool", color=MUTED, size=17):
    b = button(("  " if s and name else "") + s, action, kind)
    if name:
        b.setIcon(icon(name, color, size))
        b.setIconSize(QSize(size, size))
    return b


def centered(content, width=710, pad=25):
    band = QWidget()
    line = row(0)
    line.setContentsMargins(pad, 0, pad, 0)
    band.setLayout(line)
    line.addStretch(1)
    content.setMaximumWidth(width)
    content.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    line.addWidget(content, 10000)
    line.addStretch(1)
    return band


def wave():
    sign = label()
    sign.setPixmap(render(WAVE, 76, 48, 71, 45, 3))
    sign.setAlignment(Qt.AlignCenter)
    return sign


class Prompt(QPlainTextEdit):
    submit = Signal()
    focused = Signal(bool)

    def __init__(self):
        super().__init__(objectName="chatInput")
        self.composing = False
        self.setAccessibleName("实验指令或问题")
        self.setTabChangesFocus(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(3)
        self.textChanged.connect(self.adjust)
        self.adjust()

    def adjust(self):
        count = max(self.blockCount(), self.document().lineCount())
        self.setFixedHeight(min(5, max(2, count)) * self.fontMetrics().lineSpacing() + 12)

    def inputMethodEvent(self, event):
        self.composing = bool(event.preeditString())
        super().inputMethodEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers() & Qt.ShiftModifier:
            if not self.composing and not event.isAutoRepeat():
                self.submit.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.focused.emit(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.composing = False
        self.focused.emit(False)


class Composer(QWidget):
    request = Signal(str)
    stop = Signal()

    def __init__(self):
        super().__init__()
        self.busy = False
        base = vbox(self, 0, 0)
        base.setContentsMargins(10, 9, 10, 14)
        self.frame = QFrame(objectName="composeBox")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setOffset(0, 4)
        shadow.setBlurRadius(22)
        shadow.setColor(QColor(31, 56, 104, 20))
        self.frame.setGraphicsEffect(shadow)
        base.addWidget(self.frame)
        body = vbox(self.frame, 0, 6)
        body.setContentsMargins(15, 13, 13, 11)
        self.input = Prompt()
        body.addWidget(self.input)
        self.prefs = QFrame(objectName="chatPrefs")
        tools = row(9)
        tools.setContentsMargins(3, 11, 3, 4)
        self.prefs.setLayout(tools)
        self.cap = QSpinBox()
        self.cap.setRange(1, 12)
        self.trials = QComboBox()
        self.trials.addItem("1 次", 1)
        self.trials.addItem("3 次", 3)
        self.seed = QSpinBox()
        self.seed.setRange(0, 999999)
        for name, control, width in (
            ("调用上限", self.cap, 84),
            ("题序", self.trials, 91),
            ("种子", self.seed, 116),
        ):
            tools.addWidget(txt(name, 13, MUTED))
            control.setAccessibleName(name)
            control.setFixedWidth(width)
            tools.addWidget(control)
        tools.addStretch()
        tools.addWidget(button("重置", self.reset, "chatLink"))
        body.addWidget(self.prefs)
        self.prefs.hide()
        bar = row(5)
        self.options = glyph_button("实验设置", "tools-chat", None)
        self.options.setCheckable(True)
        self.options.toggled.connect(self.prefs.setVisible)
        bar.addWidget(self.options)
        self.override = label("", "chatHint")
        bar.addWidget(self.override)
        bar.addStretch()
        self.send = glyph_button("", "go", self.send_or_stop, "chatSend", "#ffffff", 19)
        bar.addWidget(self.send)
        body.addLayout(bar)
        self.input.textChanged.connect(self.sync)
        self.input.submit.connect(self.submit)
        self.input.focused.connect(self.focus_frame)
        self.cap.valueChanged.connect(self.status)
        self.seed.valueChanged.connect(self.status)
        self.trials.currentIndexChanged.connect(self.status)
        self.reset()
        self.set_busy(False)

    def reset(self):
        self.cap.setValue(12)
        self.trials.setCurrentIndex(0)
        self.seed.setValue(42)

    def focus_frame(self, active):
        self.frame.setProperty("active", active)
        self.frame.style().unpolish(self.frame)
        self.frame.style().polish(self.frame)

    def values(self):
        return {"budget": self.cap.value(), "trials": self.trials.currentData(), "seed": self.seed.value()}

    def status(self):
        p = self.values()
        self.override.setText(
            "  ·  ".join(
                desc
                for cond, desc in (
                    (p["budget"] != 12, f"上限 {p['budget']} 次"),
                    (p["trials"] != 1, f"{p['trials']} 次题序"),
                    (p["seed"] != 42, f"种子 {p['seed']}"),
                )
                if cond
            )
        )

    def sync(self):
        self.send.setEnabled(self.busy or bool(self.input.toPlainText().strip()))

    def set_busy(self, busy):
        self.busy = busy
        self.options.setEnabled(not busy)
        self.input.setReadOnly(busy)
        self.send.setIcon(icon("halt" if busy else "go", "#ffffff", 19))
        self.send.setToolTip("停止实验" if busy else "发送 (Enter)   ·   换行 (Shift+Enter)")
        self.send.setAccessibleName("停止实验" if busy else "发送")
        self.sync()

    def send_or_stop(self):
        if self.busy:
            self.stop.emit()
        else:
            self.submit()

    def submit(self):
        s = self.input.toPlainText().strip()
        if s and not self.busy:
            self.input.clear()
            self.request.emit(s)
