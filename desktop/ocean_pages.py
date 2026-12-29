"""研究总览、实验配置和历史批次。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGridLayout,
    QHeaderView,
    QProgressBar,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from skillrebuild.ocean_method import NAMES, STAGES

from .ocean_ui import (
    BLUE,
    BLURBS,
    INK,
    SYMBOLS,
    TEAL,
    badge,
    clear,
    picture,
    set_symbol,
    stretch_button,
    text,
)
from .theme import button, card, divider, label, row, vbox


def caption(batch):
    names = [NAMES[k] for k in batch["skills"]]
    return ("全部三项" if len(names) == 3 else "、".join(names)) + f"  ·  {batch['trials']} 次题序"


def info_row(name, data):
    line = row()
    line.addWidget(label(name, "muted"))
    line.addStretch()
    line.addWidget(text(str(data), 14, INK, 600))
    return line


class Overview(QWidget):
    configure = Signal(str)
    replay = Signal(int)
    analyse = Signal(int)
    guide = Signal()
    history = Signal()

    def __init__(self):
        super().__init__(objectName="surface")
        body = vbox(self, 0, 15)
        box, inside = card(21, 14)
        head = row()
        head.addWidget(text("Daydreaming 方法复现", 20, INK, 700))
        head.addWidget(badge("本地规则模拟", TEAL, "#e6f7f3"))
        head.addStretch()
        head.addWidget(button("论文与实现对照  ›", self.guide.emit, "link"))
        inside.addLayout(head)
        inside.addWidget(label("仅观察自建技能的最终输出，能在未见题上复现多少功能？", "muted", True))
        flow = row(7)
        self.phases = []
        for i in range(1, 6):
            phase = stretch_button(f"  0{i}\n  {STAGES[i]}", lambda _, j=i: self.show_phase(j), "phase")
            phase.setCheckable(True)
            phase.setToolTip(BLURBS[i])
            set_symbol(phase, SYMBOLS[i], BLUE, 21)
            self.phases.append(phase)
            flow.addWidget(phase, 1)
            if i != 5:
                flow.addWidget(picture("next", "#9aaec9", 13))
        inside.addLayout(flow)
        strip = row(8)
        strip.addWidget(picture("info", BLUE, 16))
        self.phase_note = label("", "muted", True)
        strip.addWidget(self.phase_note, 1)
        inside.addLayout(strip)
        body.addWidget(box)
        self.show_phase(1)
        stats, sb = card(18, 0)
        metrics = row(19)
        self.figures = []
        for i, (name, symbol) in enumerate(
            (
                ("内置技能", "offline"),
                ("已归档批次", "folder"),
                ("最近批次调用", "chip"),
                ("最近留出答对", "checkdoc"),
            )
        ):
            if i:
                metrics.addWidget(divider(True))
            column = vbox(None, 0, 5)
            title = row(7)
            title.addWidget(picture(symbol, "#627fa5", 17))
            title.addWidget(label(name, "muted"))
            title.addStretch()
            column.addLayout(title)
            val = label("", "value")
            column.addWidget(val)
            metrics.addLayout(column, 1)
            self.figures.append(val)
        sb.addLayout(metrics)
        body.addWidget(stats)
        lower = row(14)
        left, lb = card(19, 13)
        recent = row()
        recent.addWidget(label("最近批次", "section"))
        recent.addStretch()
        recent.addWidget(button("全部记录  ›", self.history.emit, "link"))
        lb.addLayout(recent)
        self.recent = vbox(None, 0, 10)
        lb.addLayout(self.recent, 1)
        lower.addWidget(left, 6)
        right, rb = card(19, 11)
        head = row()
        head.addWidget(label("从一项技能开始", "section"))
        head.addStretch()
        rb.addLayout(head)
        for key, detail in zip(NAMES, ("区间分类", "符号组合", "数值统计")):
            entry = row()
            entry.addWidget(text(NAMES[key], 14, INK, 600))
            entry.addWidget(label(detail, "muted"))
            entry.addStretch()
            entry.addWidget(button("配置  ›", lambda _, k=key: self.configure.emit(k), "link"))
            rb.addLayout(entry)
            if key != "buoy":
                rb.addWidget(divider())
        rb.addStretch()
        rb.addWidget(label("每项 12 道开发题，另有 24 道留出题。", "small", True))
        lower.addWidget(right, 4)
        body.addLayout(lower)
        body.addStretch()

    def show_phase(self, index):
        for j, b in enumerate(self.phases, 1):
            b.setChecked(j == index)
        self.phase_note.setText(BLURBS[index])

    def refresh(self, count, latest):
        clear(self.recent)
        runs = latest["runs"] if latest else []
        hits = sum(r["hits"] for r in runs)
        n = sum(len(r["rows"]) for r in runs)
        calls = sum(r["calls"] for r in runs)
        for obj, value in zip(
            self.figures,
            [str(len(NAMES)), str(count), str(calls) if runs else "—", f"{hits} / {n}" if runs else "—"],
        ):
            obj.setText(value)
        if not runs:
            self.recent.addStretch()
            self.recent.addWidget(text("还没有复现实验", 16, INK, 600))
            self.recent.addWidget(
                label("先跑一次潮位分区，逐步查看观测、选择理由和封存结果。旧版记录单独保留。", "muted", True)
            )
            action = row()
            action.addWidget(button("配置首次实验", lambda: self.configure.emit("tide"), "primary"))
            action.addStretch()
            self.recent.addLayout(action)
            self.recent.addStretch()
            return
        self.recent.addWidget(label(latest["started"] + "   ·   " + caption(latest), "muted", True))
        for key in latest["skills"]:
            group = [r for r in runs if r["skill"] == key]
            hits = sum(r["hits"] for r in group)
            total = sum(len(r["rows"]) for r in group)
            line = row()
            line.addWidget(text(NAMES[key], 14))
            bar = QProgressBar()
            bar.setMaximum(total)
            bar.setValue(hits)
            bar.setTextVisible(False)
            bar.setAccessibleName(NAMES[key] + "答对数")
            line.addWidget(bar, 1)
            line.addWidget(text(f"{hits} / {total}", 14, BLUE, 600))
            index = runs.index(group[0])
            line.addWidget(button("分析", lambda _, idx=index: self.analyse.emit(idx), "link"))
            self.recent.addLayout(line)
        self.recent.addStretch()
        actions = row()
        actions.addWidget(button("  回放过程", lambda: self.replay.emit(0), "tiny", "history"))
        actions.addWidget(button("查看结果分析", lambda: self.analyse.emit(0), "link"))
        actions.addStretch()
        self.recent.addLayout(actions)


class Setup(QWidget):
    start = Signal(dict)

    def __init__(self):
        super().__init__(objectName="surface")
        body = vbox(self, 0, 15)
        block, b = card(22, 13)
        title = row()
        title.addWidget(label("选择自建技能", "section"))
        title.addWidget(badge("Output  ·  仅最终答复"))
        title.addStretch()
        b.addLayout(title)
        options = row(10)
        self.options = {}
        for key, desc in (
            ("tide", "读数分类"),
            ("flag", "地点与作业"),
            ("buoy", "通道统计"),
            ("all", "分项评测"),
        ):
            choice = stretch_button(
                NAMES.get(key, "全部三项") + "\n" + desc, lambda _, k=key: self.select(k), "mode"
            )
            choice.setCheckable(True)
            self.options[key] = choice
            options.addWidget(choice, 1)
        b.addLayout(options)
        b.addWidget(label("每项使用已有的 12 道开发题和 24 道留出题。各次题序共享同一套留出题。", "muted", True))
        body.addWidget(block)
        mid = row(15)
        left, lb = card(21, 15)
        lb.addWidget(label("实验参数", "section"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(16)
        self.budget = QSpinBox()
        self.budget.setRange(1, 12)
        self.budget.setValue(12)
        self.trials = QComboBox()
        self.trials.addItem("1 次", 1)
        self.trials.addItem("3 次", 3)
        self.seed = QSpinBox()
        self.seed.setRange(0, 999999)
        self.seed.setValue(42)
        self.pace = QComboBox()
        for title, ms in (("逐步展示", 850), ("快速展示", 190), ("直接完成", 0)):
            self.pace.addItem(title, ms)
        for i, (title, control) in enumerate(
            (
                ("每次开发调用上限", self.budget),
                ("题序重复", self.trials),
                ("起始种子", self.seed),
                ("运行方式", self.pace),
            )
        ):
            control.setAccessibleName(title)
            grid.addWidget(label(title), i, 0)
            grid.addWidget(control, i, 1)
        grid.setColumnStretch(1, 1)
        lb.addLayout(grid)
        lb.addWidget(label("种子控制开发题顺序。重复时种子依次加一。演示速度不改变结果。", "muted", True))
        mid.addWidget(left, 5)
        right, rb = card(21, 12)
        rb.addWidget(label("本次实验", "section"))
        self.volume = text("", 21, BLUE, 700, True)
        rb.addWidget(self.volume)
        self.details = vbox(None, 0, 9)
        rb.addLayout(self.details)
        rb.addWidget(divider())
        rb.addWidget(label("调用仅统计本地练习的开发答卷。没有分歧时可能提前结束，留出评分另计。", "muted", True))
        rb.addStretch()
        self.go = button("  开始演算", self.launch, "primary", "start")
        rb.addWidget(self.go)
        mid.addWidget(right, 4)
        body.addLayout(mid)
        body.addWidget(
            label(
                "使用有限的课堂规则和候选模板，不请求大模型。完成后自动保存报告、明细和两份课堂文件。",
                "muted",
                True,
            )
        )
        body.addStretch()
        self.budget.valueChanged.connect(self.update_summary)
        self.trials.currentIndexChanged.connect(self.update_summary)
        self.select("tide")

    def select(self, key):
        if key not in self.options:
            return
        self.key = key
        for name, btn in self.options.items():
            btn.setChecked(name == key)
        self.update_summary()

    def update_summary(self):
        n = 3 if self.key == "all" else 1
        t = self.trials.currentData()
        self.volume.setText(f"{n} 项技能   ×   {t} 次题序")
        clear(self.details)
        for name, val in (
            ("开发调用上限", f"{t * n * self.budget.value()} 次"),
            ("每次留出题量", "24 题"),
            ("外部模型请求", "0 次"),
        ):
            self.details.addLayout(info_row(name, val))

    def launch(self):
        self.start.emit(
            {
                "skills": list(NAMES) if self.key == "all" else [self.key],
                "trials": self.trials.currentData(),
                "budget": self.budget.value(),
                "seed": self.seed.value(),
                "pace": self.pace.currentData(),
            }
        )


class ArchivePage(QWidget):
    openBatch = Signal(str, str)
    old = Signal()

    def __init__(self):
        super().__init__(objectName="surface")
        self.batches = []
        body = vbox(self, 0, 14)
        box, b = card(18, 12)
        line = row()
        self.count = label("", "section")
        line.addWidget(self.count)
        line.addStretch()
        self.filter = QComboBox()
        self.filter.addItem("全部技能", "all")
        for key, name in NAMES.items():
            self.filter.addItem(name, key)
        self.filter.currentIndexChanged.connect(self.fill)
        line.addWidget(self.filter)
        b.addLayout(line)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["开始时间", "技能", "题序次数", "开发调用", "起始种子"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(43)
        self.table.setAlternatingRowColors(True)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Stretch)
        h.setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 196)
        self.table.setMinimumHeight(240)
        self.table.itemDoubleClicked.connect(lambda _: self.pick("analyse"))
        b.addWidget(self.table, 1)
        self.empty = label("没有匹配的批次。完成本地演算后，报告与证据会在这里归档。", "muted", True)
        b.addWidget(self.empty)
        bar = row()
        self.actions = []
        for name, action, kind in (
            ("结果分析", "analyse", "primary"),
            ("回放过程", "replay", ""),
            ("按此配置", "reuse", ""),
            ("报告与数据", "folder", ""),
        ):
            btn = button(name, lambda _, a=action: self.pick(a), kind)
            self.actions.append(btn)
            bar.addWidget(btn)
        bar.addStretch()
        b.addLayout(bar)
        body.addWidget(box)
        old = row()
        old.addWidget(label("旧版模拟与模型记录保留在原目录，不参与本页统计。", "muted", True), 1)
        old.addWidget(button("打开旧版目录  ›", self.old.emit, "link"))
        body.addLayout(old)
        body.addStretch()

    def refresh(self, batches):
        self.batches = batches
        self.fill()

    def fill(self):
        key = self.filter.currentData()
        self.visible_batches = [b for b in self.batches if key == "all" or key in b["skills"]]
        self.count.setText(f"本地规则模拟   ·   {len(self.visible_batches)} 批")
        self.table.setRowCount(len(self.visible_batches))
        for i, batch in enumerate(self.visible_batches):
            names = "、".join(NAMES[k] for k in batch["skills"])
            for col, item in enumerate(
                (
                    batch["started"],
                    "全部三项" if len(batch["skills"]) == 3 else names,
                    batch["trials"],
                    batch["total_calls"],
                    batch["seed"],
                )
            ):
                cell = QTableWidgetItem(str(item))
                cell.setTextAlignment(Qt.AlignCenter)
                cell.setToolTip(names + "  ·  " + batch["id"])
                self.table.setItem(i, col, cell)
        for btn in self.actions:
            btn.setEnabled(bool(self.visible_batches))
        self.empty.setVisible(not self.visible_batches)
        self.table.setVisible(bool(self.visible_batches))
        if self.visible_batches:
            self.table.selectRow(0)

    def pick(self, action):
        i = self.table.currentRow()
        if 0 <= i < len(self.visible_batches):
            self.openBatch.emit(self.visible_batches[i]["id"], action)
