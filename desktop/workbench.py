"""Experiment controls. No model calls occur in the plan preview."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QSpinBox, QVBoxLayout, QWidget
from skillrebuild.model_study import Plan

from .art import BLUE, TEAL, glyph
from .theme import label, row, card, vbox, button, divider
from .plot import ResultPlot

MODES = {
    "offline": ("规则模拟", "本地运行，无需密钥", "运行模拟", BLUE, "#e3edff"),
    "pilot": ("模型试跑", "潮位分区 · 单次题序", "开始试跑", TEAL, "#e0f6f3"),
    "full": ("完整实验", "三项练习 · 三次题序", "开始实验", "#7652da", "#efeaff"),
}


class Choice(QPushButton):
    def __init__(self, mode):
        super().__init__(objectName="mode")
        name, text, _, color, tint = MODES[mode]
        self.setCheckable(True)
        self.setFixedHeight(82)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)
        box = QHBoxLayout(self)
        box.setContentsMargins(14, 0, 13, 0)
        box.setSpacing(11)
        sign = label()
        sign.setPixmap(glyph(mode, color, 23))
        sign.setStyleSheet(f"background:{tint};border-radius:10px;")
        sign.setAlignment(Qt.AlignCenter)
        sign.setFixedSize(40, 40)
        box.addWidget(sign)
        caption = QVBoxLayout()
        caption.setSpacing(4)
        caption.addStretch()
        self.name = label(name)
        caption.addWidget(self.name)
        caption.addWidget(label(text, "small"))
        caption.addStretch()
        box.addLayout(caption, 1)
        self.circle = label()
        self.circle.setFixedSize(15, 15)
        box.addWidget(self.circle)
        self.toggled.connect(self.refresh)
        self.refresh(False)

    def refresh(self, checked):
        self.name.setStyleSheet("font-size:15px;font-weight:600;color:" + (BLUE if checked else "#1d2c47"))
        self.circle.setStyleSheet(
            "border-radius:7px;background:white;border:"
            + ("5px solid #3162ee;" if checked else "1px solid #c5cfde;")
        )


class Number(QSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class Workbench(QWidget):
    start = Signal(str)

    def __init__(self):
        super().__init__(objectName="surface")
        layout = vbox(self, 0, 18)
        form, body = card(22, 16)
        layout.addWidget(form)
        title = row()
        title.addWidget(label("新建实验", "section"))
        title.addStretch()
        self.scope = label("", "muted")
        title.addWidget(self.scope)
        body.addLayout(title)
        self.buttons = QButtonGroup(self)
        self.modes = {}
        mode_row = row(14)
        for i, mode in enumerate(MODES):
            obj = Choice(mode)
            self.buttons.addButton(obj, i)
            mode_row.addWidget(obj, 1)
            self.modes[mode] = obj
        self.modes["offline"].setChecked(True)
        self.buttons.idClicked.connect(self.change)
        body.addLayout(mode_row)
        fields = row(14)
        self.spins = []
        for text, low, high, init, tip in (
            ("题序种子", -2147483647, 2147483647, 42, "只控制开发题的排列顺序。每次重复时种子增加 1。"),
            ("每组调用预算", 1, 12, 12, "每个技能、每个题序、每种方法可调用原始技能的次数。"),
            ("观测间隔", 1, 12, 1, "每隔几次目标调用保留一个版本。初始与最终版本始终保留。"),
        ):
            col = QVBoxLayout()
            col.setSpacing(7)
            title = label(text)
            title.setToolTip(tip)
            col.addWidget(title)
            spin = Number()
            spin.setRange(low, high)
            spin.setValue(init)
            spin.setAccessibleName(text)
            spin.setToolTip(tip)
            spin.valueChanged.connect(self.preview)
            self.spins.append(spin)
            col.addWidget(spin)
            fields.addLayout(col, 1)
        self.seed, self.budget, self.interval = self.spins
        body.addLayout(fields)
        body.addWidget(divider())
        foot = row()
        info = label()
        info.setPixmap(glyph("info", BLUE, 18))
        foot.addWidget(info)
        self.preview_text = label("", "muted", True)
        foot.addWidget(self.preview_text, 1)
        self.execute = button("", lambda: self.start.emit(self.mode), "primary", "start")
        self.execute.setMinimumHeight(40)
        foot.addWidget(self.execute)
        body.addLayout(foot)
        self.plot = ResultPlot()
        layout.addWidget(self.plot, 1)
        self.mode = "offline"
        self.values = {"offline": [12, 1], "pilot": [2, 3], "full": [12, 3]}
        self.change(0)

    def change(self, index):
        self.values[self.mode] = [self.budget.value(), self.interval.value()]
        self.mode = list(MODES)[index]
        self.modes[self.mode].setChecked(True)
        budget, step = self.values[self.mode]
        self.budget.setValue(budget)
        self.interval.setValue(step)
        self.budget.setEnabled(self.mode != "pilot")
        self.interval.setEnabled(self.mode != "offline")
        self.execute.setText("  " + MODES[self.mode][2])
        self.preview()

    def params(self):
        seed, budget, step = (s.value() for s in self.spins)
        # Keep the same pilot fingerprint as run_models.py without --budget.
        return seed, 12 if self.mode == "pilot" else budget, step

    def preview(self):
        if self.mode == "offline":
            self.scope.setText("潮位分区   /   旗语译码   /   浮标统计")
            note = f"3 次题序   ·   {18 * self.budget.value()} 次本地目标调用   ·   不请求模型"
        else:
            plan = Plan(self.mode == "pilot", *self.params())
            self.scope.setText("观测点     " + "   /   ".join(map(str, plan.points)))
            count = plan.limit * 2 * plan.trials * len(plan.skills)
            note = f"{count} 次开发目标调用   ·   含复查与留出评分，最多 {plan.upper:,} 次模型请求"
        self.preview_text.setText(note)
