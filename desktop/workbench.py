"""Choose a task without starting any requests. Settings are optional."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QComboBox, QSpinBox, QWidget
from skillrebuild.model_study import Plan

from .actors import SUBJECTS, overview
from .art import BLUE, glyph, icon
from .theme import label, row, card, vbox, button, divider
from .plot import ResultPlot

MODES = {"pilot": "快速试跑", "full": "正式实验"}


class Number(QSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class Subject(QComboBox):
    def wheelEvent(self, event):
        event.ignore()


class Workbench(QWidget):
    start = Signal(str)
    configure = Signal()
    example = Signal()

    def __init__(self):
        super().__init__(objectName="surface")
        self.mode = "pilot"
        self.ready = False
        self.values = {"pilot": [2, 3], "full": [12, 3]}
        layout = vbox(self, 0, 16)
        layout.addWidget(overview(self.example.emit))
        form, body = card(20, 14)
        layout.addWidget(form)
        head = row(6)
        head.addWidget(label("开始一次实验", "section"))
        head.addStretch()
        self.buttons = QButtonGroup(self)
        self.modes = {}
        for i, (mode, title) in enumerate(MODES.items()):
            obj = button(title, kind="tab")
            obj.setCheckable(True)
            obj.setAccessibleName(title)
            self.buttons.addButton(obj, i)
            self.modes[mode] = obj
            head.addWidget(obj)
        self.buttons.idClicked.connect(self.change)
        body.addLayout(head)
        main = row(14)
        mark = label()
        mark.setPixmap(glyph("offline", BLUE, 22))
        main.addWidget(mark)
        self.name = label("潮位分区")
        self.name.setStyleSheet("font-size:16px; font-weight:600;")
        main.addWidget(self.name)
        self.subject = Subject()
        self.subject.setAccessibleName("选择学习的技能")
        self.subject.addItem("全部三项技能", None)
        for key, name in SUBJECTS.items():
            self.subject.addItem(name, key)
        self.subject.setMinimumWidth(155)
        self.subject.currentIndexChanged.connect(self.preview)
        main.addWidget(self.subject)
        self.summary = label("", "muted", True)
        main.addWidget(self.summary, 1)
        self.more = button("更多设置  ＋", self.toggle, "link")
        self.more.setCheckable(True)
        main.addWidget(self.more)
        body.addLayout(main)
        self.advanced = QWidget()
        advanced = vbox(self.advanced, 0, 8)
        fields = row(14)
        self.spins = []
        for text, low, high, init, tip in (
            ("题目顺序种子", -2147483647, 2147483647, 42, "仅影响学习时的题目顺序，每次重复加 1。"),
            ("每个影子学习几轮", 1, 12, 2, "一轮向目标提问一次。试跑固定为两轮。"),
            ("每隔几轮保存评分版本", 1, 12, 3, "首尾版本始终评分。"),
        ):
            col = vbox(None, 0, 6)
            title = label(text, "muted")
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
        advanced.addLayout(fields)
        self.scope = label("", "muted", True)
        advanced.addWidget(self.scope)
        self.advanced.hide()
        body.addWidget(self.advanced)
        body.addWidget(divider())
        foot = row(8)
        self.preview_text = label("", "muted", True)
        foot.addWidget(self.preview_text, 1)
        self.execute = button("", self.begin, "primary", "start")
        self.execute.setMinimumHeight(40)
        foot.addWidget(self.execute)
        body.addLayout(foot)
        self.plot = ResultPlot()
        self.plot.hide()
        layout.addWidget(self.plot)
        layout.addStretch()
        self.change(0)

    def begin(self):
        if self.ready:
            self.start.emit(self.mode)
        else:
            self.configure.emit()

    def set_ready(self, ready):
        self.ready = ready
        self.preview()

    def toggle(self, checked):
        self.advanced.setVisible(checked)
        self.more.setText("收起设置  −" if checked else "更多设置  ＋")

    def change(self, index):
        self.values[self.mode] = [self.budget.value(), self.interval.value()]
        self.mode = list(MODES)[index]
        self.modes[self.mode].setChecked(True)
        budget, step = self.values[self.mode]
        self.budget.setValue(budget)
        self.interval.setValue(step)
        pilot = self.mode == "pilot"
        self.budget.setEnabled(not pilot)
        self.name.setVisible(pilot)
        self.subject.setVisible(not pilot)
        self.preview()

    def params(self):
        seed, budget, step = (s.value() for s in self.spins)
        return seed, 12 if self.mode == "pilot" else budget, step

    def only_skill(self):
        return self.subject.currentData() if self.mode == "full" else None

    def preview(self, *_):
        plan = Plan(self.mode == "pilot", *self.params(), self.only_skill())
        if plan.pilot:
            self.summary.setText("每个影子学 2 轮，再用 6 道新题测试。适合第一次运行。")
        else:
            which = "重复 3 次。" if plan.only_skill else "潮位、旗语、浮标各做 3 次。"
            self.summary.setText(which + f"每次学 {plan.limit} 轮，用 24 道新题测试。")
        points = "、".join(str(n) for n in plan.points[1:])
        self.scope.setText(f"评分版本包括学习前，以及第 {points} 轮结束时保留的 Skill。")
        note = "启动前会再次确认。" if self.ready else "先配置一个模型，四个角色就能共用。"
        self.preview_text.setText(f"最多 {plan.upper:,} 次模型请求。{note}")
        self.execute.setText(("  开始试跑" if plan.pilot else "  开始实验") if self.ready else "  配置模型")
        self.execute.setIcon(icon("start" if self.ready else "settings", "white", 18))
