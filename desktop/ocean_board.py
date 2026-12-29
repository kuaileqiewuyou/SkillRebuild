"""可逐步运行、暂停、快进和回看已记录事件的本地教学工作台。"""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QComboBox, QPlainTextEdit, QProgressBar, QSlider, QWidget

from skillrebuild.ocean_method import NAMES, STAGES, steps

from .ocean_ui import (
    BLUE,
    FADED,
    INK,
    TEAL,
    badge,
    clear,
    horizontal,
    set_symbol,
    slab,
    text,
)
from .theme import button, card, divider, label, row, vbox


class Board(QWidget):
    completed = Signal(dict)
    failed = Signal(str)
    analyse = Signal(int)
    configure = Signal()

    def __init__(self):
        super().__init__(objectName="surface")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.process = None
        self.batch = None
        self.frames = []
        self.cursor = 0
        self.tab = 0
        self.pace = 850
        self.trial_index = 0
        body = vbox(self, 0, 13)
        self.empty, waiting = card(25, 14)
        waiting.addWidget(label("还没有运行中的实验", "section"))
        waiting.addWidget(label("选择一个自建技能，逐步查看课堂答卷、比较依据和每件产物。", "muted", True))
        actions = row()
        actions.addWidget(button("配置实验", self.configure.emit, "primary"))
        actions.addStretch()
        waiting.addLayout(actions)
        body.addWidget(self.empty)
        self.workspace = QWidget()
        body.addWidget(self.workspace)
        self.workspace.hide()
        grid = vbox(self.workspace, 0, 13)
        tools = row(8)
        self.state = badge("本地演算")
        tools.addWidget(self.state)
        self.subject = label("", "section")
        tools.addWidget(self.subject)
        self.selector = QComboBox()
        self.selector.setMinimumWidth(183)
        self.selector.setAccessibleName("回放技能与试次")
        self.selector.currentIndexChanged.connect(self.pick)
        tools.addWidget(self.selector)
        tools.addStretch()
        self.tick = button("暂停", self.toggle, "tiny")
        self.next = button("下一步", self.single, "tiny")
        self.fast = button("直接完成", self.finish, "tiny")
        self.stop = button("停止", self.cancel, "tiny")
        self.result = button("查看结果分析  ›", lambda: self.analyse.emit(self.trial_index), "primary")
        for btn in (self.tick, self.next, self.fast, self.stop, self.result):
            tools.addWidget(btn)
        grid.addLayout(tools)
        self.track, ctrls = horizontal()
        self.prev = button("上一步", lambda: self.seek(self.cursor - 1), "tiny")
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setAccessibleName("选择回放步骤")
        self.slider.sliderPressed.connect(self.pause)
        self.slider.valueChanged.connect(self.seek)
        self.position = label("", "muted")
        ctrls.addWidget(self.prev)
        ctrls.addWidget(self.slider, 1)
        ctrls.addWidget(self.position)
        grid.addWidget(self.track)

        middle = row(12)
        stages, lane = card(10, 5)
        stages.setFixedWidth(149)
        lane.addSpacing(6)
        lane.addWidget(text("  实验阶段", 15, INK, 600))
        lane.addSpacing(6)
        self.phase_buttons = []
        for i in range(1, 6):
            btn = button(f"{i:02}   {STAGES[i]}", lambda _, j=i: self.jump(j), "step")
            btn.setCheckable(True)
            self.phase_buttons.append(btn)
            lane.addWidget(btn)
        lane.addStretch()
        middle.addWidget(stages)
        center, c = card(17, 10)
        self.head = text("", 17, INK, 700, True)
        c.addWidget(self.head)
        self.note = label("", "muted", True)
        c.addWidget(self.note)
        self.input = text("", 15, INK, 600, True)
        c.addWidget(self.input)
        self.compare = vbox(None, 0, 7)
        c.addLayout(self.compare)
        self.verdict = text("", 14, TEAL, 600, True)
        c.addWidget(self.verdict)
        c.addStretch()
        middle.addWidget(center, 1)
        stats, s = card(15, 9)
        stats.setFixedWidth(166)
        s.addWidget(text("本次开发调用", 13, FADED))
        self.cost = label("", "value")
        s.addWidget(self.cost)
        self.gauge = QProgressBar()
        self.gauge.setTextVisible(False)
        s.addWidget(self.gauge)
        s.addWidget(label("本地规则答卷", "small"))
        s.addSpacing(3)
        s.addWidget(divider())
        self.mini = []
        for title in ("当前题序种子", "外部模型请求", "留出集状态"):
            s.addWidget(label(title, "muted"))
            v = text("", 14, INK, 600)
            s.addWidget(v)
            self.mini.append(v)
        s.addStretch()
        middle.addWidget(stats)
        grid.addLayout(middle)

        bot, base = card(13, 8)
        tabs = row(3)
        self.tabs = []
        for i, title in enumerate(("过程记录", "规则表", "说明文件")):
            btn = button(title, lambda _, j=i: self.display_tab(j), "tab")
            btn.setCheckable(True)
            tabs.addWidget(btn)
            self.tabs.append(btn)
        tabs.addStretch()
        self.version = label("", "small")
        self.file_choice = QComboBox()
        self.file_choice.setMinimumWidth(147)
        self.file_choice.setAccessibleName("选择复核文件版本")
        self.file_choice.currentIndexChanged.connect(self.display_version)
        tabs.addWidget(self.file_choice)
        tabs.addWidget(self.version)
        base.addLayout(tabs)
        self.editor = QPlainTextEdit()
        self.editor.setReadOnly(True)
        self.editor.setAccessibleName("记录与课堂文件快照")
        self.editor.setFixedHeight(125)
        base.addWidget(self.editor)
        grid.addWidget(bot)
        body.addStretch()

    def begin(self, params):
        self.timer.stop()
        self.batch = None
        self.frames = []
        self.trial_index = 0
        self.pace = params["pace"]
        self.budget = params["budget"]
        self.meta = [
            (NAMES[key], n + 1, params["seed"] + n) for key in params["skills"] for n in range(params["trials"])
        ]
        self.process = steps(**{k: v for k, v in params.items() if k != "pace"})
        self.workspace.show()
        self.empty.hide()
        self.tab = 0
        self.state.setText("本地演算")
        self.mode(True)
        self.timer.start(self.pace)
        self.advance()

    def mode(self, live):
        self.track.setVisible(not live)
        self.selector.setVisible(not live)
        self.subject.setVisible(live)
        self.fast.setVisible(live)
        self.stop.setVisible(live)
        self.result.setVisible(not live)
        self.tick.setText("暂停" if live else "播放")
        self.next.setEnabled(True)
        self.tick.setEnabled(True)

    def pause(self):
        self.timer.stop()
        self.tick.setText("继续" if self.process else "播放")
        if self.process:
            self.state.setText("已暂停")

    def toggle(self):
        if self.timer.isActive():
            self.pause()
            return
        if not self.process and self.cursor >= len(self.frames) - 1:
            self.seek(0)
        self.timer.start(self.pace if self.process else 1100)
        self.tick.setText("暂停")
        if self.process:
            self.state.setText("本地演算")

    def single(self):
        self.pause()
        self.advance()

    def advance(self):
        if not self.process:
            if self.frames and self.cursor + 1 < len(self.frames):
                self.seek(self.cursor + 1)
            if self.cursor >= len(self.frames) - 1:
                self.pause()
            return
        try:
            idx, event = next(self.process)
            self.frames.append((idx, event))
            self.cursor = len(self.frames) - 1
            if self.pace:
                self.show_event()
            if event["stage"] == 5 and idx == len(self.meta) - 1:
                self.advance()
        except StopIteration as done:
            self.timer.stop()
            self.process = None
            self.completed.emit(done.value)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            self.cancel()
            self.failed.emit(str(exc))

    def finish(self):
        self.timer.stop()
        self.pace = 0
        while self.process:
            self.advance()

    def cancel(self):
        self.timer.stop()
        if self.process:
            self.process.close()
        self.process = self.batch = None
        self.frames = []
        self.empty.show()
        self.workspace.hide()

    def replay(self, batch, index=0, last=False):
        if self.process:
            return
        self.timer.stop()
        self.mode(False)
        self.state.setText("已完成" if last else "记录回放")
        self.workspace.show()
        self.empty.hide()
        self.batch = batch
        self.budget = batch["budget"]
        self.meta = [(r["title"], r["trial"], r["seed"]) for r in batch["runs"]]
        self.selector.blockSignals(True)
        self.selector.clear()
        for name, n, _ in self.meta:
            self.selector.addItem(f"{name}  ·  第 {n} 次")
        self.selector.setCurrentIndex(index)
        self.selector.blockSignals(False)
        self.pick(index, last)

    def pick(self, index, last=False):
        if index < 0 or not self.batch:
            return
        self.pause()
        self.tab = 0
        self.frames = [(index, event) for event in self.batch["runs"][index]["events"]]
        self.slider.blockSignals(True)
        self.slider.setRange(0, len(self.frames) - 1)
        self.slider.blockSignals(False)
        self.seek(len(self.frames) - 1 if last else 0)

    def seek(self, pos):
        if not self.frames or self.process:
            return
        self.cursor = max(0, min(len(self.frames) - 1, pos))
        self.slider.blockSignals(True)
        self.slider.setValue(self.cursor)
        self.slider.blockSignals(False)
        self.prev.setEnabled(self.cursor > 0)
        self.next.setEnabled(self.cursor < len(self.frames) - 1)
        self.position.setText(f"步骤 {self.cursor + 1} / {len(self.frames)}")
        self.show_event()

    def jump(self, stage):
        self.pause()
        self.seek(next(i for i, (_, ev) in enumerate(self.frames) if ev["stage"] == stage))

    def show_event(self):
        index, event = self.frames[self.cursor]
        self.trial_index = index
        title, n, seed = self.meta[index]
        self.subject.setText(f"{title}   ·   第 {n} 次   ({index + 1}/{len(self.meta)})")
        stage = event["stage"]
        for i, btn in enumerate(self.phase_buttons, 1):
            btn.setEnabled(not self.process or i <= stage)
            btn.setChecked(i == stage)
            btn.setAttribute(Qt.WA_TransparentForMouseEvents, bool(self.process))
            btn.setFocusPolicy(Qt.NoFocus if self.process else Qt.StrongFocus)
            if i < stage:
                set_symbol(btn, "tick", TEAL, 16)
                btn.setText(f"  {STAGES[i]}")
            else:
                btn.setIcon(QIcon())
                btn.setText(f"{i:02}   {STAGES[i]}")
        self.cost.setText(f"{event['calls']} / {self.budget}")
        self.gauge.setMaximum(self.budget)
        self.gauge.setValue(event["calls"])
        for obj, value in zip(self.mini, (str(seed), "0 次", "已评分" if stage == 5 else "尚未评分")):
            obj.setText(value)
        self.head.setText(event["title"])
        self.note.setText(event["detail"])
        self.input.setVisible(bool(event["question"]))
        self.input.setText(event["question"])
        clear(self.compare)
        if event["observed"]:
            answers = row(7)
            for name, value, color, bg in (
                ("原始规则", event["observed"], BLUE, "#edf3ff"),
                ("无技能对照", event["plain"], INK, "#f3f6fa"),
            ):
                pane, inner = slab(bg, 9, 2)
                inner.addWidget(label(name, "small"))
                inner.addWidget(text(value, 15, color, 600, True))
                answers.addWidget(pane, 1)
            self.compare.addLayout(answers)
        self.compare.addWidget(divider())
        if stage == 2:
            compare = row(8)
            for alt in event["choices"]:
                match = bool(event["observed"] and event["observed"] == alt["response"])
                pane, inner = slab("#e7f7f2" if match else "#f5f7fa", 9, 3)
                inner.addWidget(
                    text(alt["name"] + ("  ·  一致" if match else ""), 13, TEAL if match else FADED, 500, True)
                )
                inner.addWidget(text(alt["response"], 14, INK, 600, True))
                compare.addWidget(pane, 1)
            self.compare.addLayout(compare)
        else:
            for alt in event["choices"]:
                line = row(8)
                line.addWidget(text(alt["name"], 13, FADED, 400, True), 2)
                line.addWidget(text(alt["response"], 13, INK, 600, True), 4)
                self.compare.addLayout(line)
        self.verdict.setText(event["decision"])
        if any(x in event["decision"] for x in ("未决", "不判胜", "证据不足")):
            self.verdict.setStyleSheet("color:#9c5519;font-size:14px;font-weight:600;")
        else:
            self.verdict.setStyleSheet("color:#087f74;font-size:14px;font-weight:600;")
        self.display_tab(self.tab)

    def display_tab(self, index):
        self.tab = index
        for i, b in enumerate(self.tabs):
            b.setChecked(i == index)
        current = [e for idx, e in self.frames[: self.cursor + 1] if idx == self.trial_index]
        if not current:
            return
        snapshot = next((ev["snapshot"] for ev in reversed(current) if "snapshot" in ev), {})
        self.version.setText(
            ("已封存" if current[-1]["stage"] >= 4 else "开发快照") + f"   ·   第 {len(current)} 步"
        )
        self.file_choice.hide()
        if index:
            filename = "rules.json" if index == 1 else "SKILL.md"
            self.editor.setPlainText(snapshot.get(filename, "此步暂无快照"))
            audit = next((e for e in reversed(current) if e.get("file") == filename), None)
            if audit and len(audit.get("versions", [])) > 1:
                self.file_choice.blockSignals(True)
                self.file_choice.clear()
                for i, data in enumerate(audit["versions"]):
                    self.file_choice.addItem(
                        f"版本 {i + 1}" + ("  ·  保留" if i == audit["selected"] else ""), data
                    )
                self.file_choice.setCurrentIndex(audit["selected"])
                self.file_choice.blockSignals(False)
                self.file_choice.show()
        else:
            self.editor.setPlainText(
                "\n".join(
                    f"{n:02d}    {STAGES[e['stage']]}    {e['title']}    {e['question']}    {e['decision']}"
                    for n, e in enumerate(current, 1)
                )
            )
            self.editor.verticalScrollBar().setValue(self.editor.verticalScrollBar().maximum())

    def display_version(self, index):
        if index >= 0:
            self.editor.setPlainText(self.file_choice.itemData(index))
