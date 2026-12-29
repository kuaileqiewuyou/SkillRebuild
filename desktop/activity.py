"""Read-only views of the answers and Skill drafts already produced by the experiment."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDialog, QPlainTextEdit, QStackedWidget, QWidget

from .actors import ACTORS, SUBJECTS, DECISIONS, pane, portrait, tint
from .art import BLUE
from .theme import button, divider, label, row, vbox

STEPS = (
    ("target", "目标作答"), ("attempt", "影子试答"), ("write", "修改 Skill"), ("test", "检验修改"),
)
ACTIONS = {
    "target_start": "目标 Agent 正在按原始 Skill 答题",
    "target_done": "目标 Agent 已交出答案",
    "attempt_start": "{name} 正在用自己的规则作答",
    "attempt_done": "{name} 已作答，准备对照答案",
    "write_start": "{name} 正在对照答案修改 Skill",
    "write_done": "{name} 已返回修改结果",
    "test_start": "{name} 正在用新版 Skill 重做例题",
    "test_done": "正在比较修改前后的表现",
    "decision": "{name} 已完成本轮学习",
    "score_start": "{name} 正在做新题",
    "score_done": "{name} 已交卷",
}


def describe(event):
    actor = ACTORS[event["role"]][0]
    text = ACTIONS[event["kind"]].format(name=actor)
    if event["replay"]:
        text = f"核对已有记录  ·  {actor}"
    return text


def readable(value):
    return "无法解析" if value is None else str(value)


class Answer(QWidget):
    """One answer, with a role-specific illustration and a short status line."""
    def __init__(self, actor, title):
        super().__init__()
        body = vbox(self)
        tile = pane(actor)
        body.addWidget(tile)
        layout = vbox(tile, 13, 5)
        header = row(6)
        header.addWidget(portrait(actor, 34))
        header.addWidget(tint(actor, title, 14), 1)
        layout.addLayout(header)
        self.value = label("—")
        self.value.setStyleSheet("font-size:21px; font-weight:700; padding-left:4px;")
        layout.addWidget(self.value)
        self.note = label("", "muted", True)
        self.note.setStyleSheet("padding-left:4px; color:#536783; font-size:13px;")
        layout.addWidget(self.note)

    def display(self, value, note):
        self.value.setText(value)
        self.note.setText(note)


class Lesson(QWidget):
    """Show all three answers in a single row. Keep unverified drafts distinct from retained rules."""
    def __init__(self):
        super().__init__()
        body = vbox(self, 0, 12)
        self.steps = []
        trail = row(8)
        for i, (_, title) in enumerate(STEPS):
            if i:
                trail.addWidget(divider(), 1)
            step = label(f"{i + 1}   {title}")
            self.steps.append(step)
            trail.addWidget(step)
        body.addLayout(trail)
        self.question = label("", "section", True)
        self.question.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.addWidget(self.question)
        self.answers = QStackedWidget()
        self.tiles = {}
        for role in ("basic", "review"):
            panel = QWidget()
            strip = row(10)
            strip.setContentsMargins(0, 0, 0, 0)
            panel.setLayout(strip)
            name = ACTORS[role][0]
            trio = (Answer("original", "目标 Agent"), Answer(role, f"{name} · 修改前"),
                    Answer(role, f"{name} · 试用新规则"))
            for tile in trio:
                strip.addWidget(tile, 1)
            self.answers.addWidget(panel)
            self.tiles[role] = trio
        body.addWidget(self.answers)
        info = row(8)
        self.heading = label("本轮 Skill", "section")
        info.addWidget(self.heading)
        self.badge = label("", "tag")
        info.addWidget(self.badge)
        info.addStretch()
        self.tabs = []
        for i, name in enumerate(("修改前", "新写的", "最终保留")):
            tab = button(name, lambda _, n=i: self.choose(n), "tab")
            tab.setCheckable(True)
            self.tabs.append(tab)
            info.addWidget(tab)
        body.addLayout(info)
        self.why = label("", wrap=True)
        self.why.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.addWidget(self.why)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setAccessibleName("影子 Agent 的 Skill 正文")
        self.text.setMinimumHeight(76)
        self.text.setStyleSheet("QPlainTextEdit {background:#F6F8FC; color:#263A59; padding:10px;"
                                "border:1px solid #E0E7F1; border-radius:9px; font-size:14px;}")
        body.addWidget(self.text, 1)
        self.content = ("", "", "")

    def choose(self, index):
        for i, tab in enumerate(self.tabs):
            tab.setChecked(i == index)
        self.text.setPlainText(self.content[index])

    def show_state(self, current):
        role = current["method"]
        self.answers.setCurrentIndex(int(role == "review"))
        phase = current["kind"].split("_")[0]
        active = next((i for i, (code, _) in enumerate(STEPS) if code == phase), 4)
        for i, obj in enumerate(self.steps):
            colour, bg = (BLUE, "#EAF1FF") if i == active else (
                ("#087E72", "#EAF9F5") if i < active else ("#697C97", "#F3F6FA")
            )
            obj.setStyleSheet(f"background:{bg}; color:{colour}; border-radius:6px;"
                              "font-weight:600; font-size:13px; padding:6px 11px;")
        self.question.setText(current["question"])
        self.heading.setText(ACTORS[role][0] + " 的 Skill")
        teacher, old, new = self.tiles[role]
        target = current.get("target")
        if "target" in current:
            teacher.display(readable(target), "原始 Skill 给出的回答" if target is not None else "没有获得有效答案")
        else:
            teacher.display("作答中…", "正在使用原始 Skill")
        for tile, key, doing, waiting in (
            (old, "attempt", "正在按当前规则答题", "等待目标作答"),
            (new, "test", "正在用新规则再答一次", "等待改写 Skill"),
        ):
            if key in current:
                answer = current[key]
                note = ("与目标一致" if target == answer else "与目标不同") if answer is not None else "没有获得有效答案"
                tile.display(readable(answer), note)
            elif phase == key:
                tile.display("作答中…", doing)
            elif phase == "decision":
                tile.display("未重做", "本轮没有试用新版")
            else:
                tile.display("—", waiting)
        item = current.get("item", {})
        verdict = item.get("decision", "")
        error = current.get("error", "")
        analysis = " ".join(current.get("analysis", "").split())
        detail = "正在等待两份答案，影子只会看到目标的回答。"
        if active == 1:
            detail = "影子先独立作答，再与目标的答案对照。"
        if active >= 2:
            detail = analysis or error or "正在结合本轮答案和已做过的例题整理规则。"
        if item.get("note") and item["note"] != detail:
            detail += "   " + DECISIONS.get(item["note"], item["note"])
        self.why.setText(detail)
        self.badge.setText(verdict or ("改写失败" if error else "待验证" if current.get("candidate")
                                      else "正在改写" if active >= 2 else "当前版本"))
        warn = verdict in ("不采用", "回退") or error
        color, tint_bg = ("#A55212", "#FFF2DD") if warn else (
            ("#087565", "#E3F7EF") if verdict else (BLUE, "#EAF1FF")
        )
        self.badge.setStyleSheet(f"color:{color}; background:{tint_bg};")
        self.content = (
            current.get("previous") or "当前 Skill 为空。影子会从看过的例题中学习规则。",
            current.get("candidate") or error or "本轮还没有生成新规则。",
            item.get("retained") or "这一轮结束后，影子的 Skill 仍为空。",
        )
        self.tabs[1].setEnabled(bool(current.get("candidate") or error))
        self.tabs[2].setEnabled(bool(item))
        self.choose(2 if item else (1 if current.get("candidate") or error else 0))


class Scores(QWidget):
    def __init__(self):
        super().__init__()
        layout = vbox(self, 0, 10)
        layout.addWidget(label("学完了，用新题测一测", "section"))
        layout.addWidget(label("所有角色做同一套题，按题库标准计分。测试结果不会交给影子继续学习。", "muted", True))
        self.rows = {}
        for role in ("original", "basic", "review", "plain"):
            block = pane(role)
            strip = row(12)
            strip.setContentsMargins(13, 9, 16, 9)
            block.setLayout(strip)
            strip.addWidget(portrait(role, 40))
            strip.addWidget(tint(role, ACTORS[role][0]), 2)
            stage, result = label("", "muted", True), tint(role, "", 16)
            strip.addWidget(stage, 3)
            strip.addWidget(result)
            layout.addWidget(block)
            self.rows[role] = (stage, result)
        layout.addStretch()
        self.group = None

    def update_score(self, event):
        here = event["skill"], event["trial"]
        if self.group != here:
            self.group = here
            for state, result in self.rows.values():
                state.setText("等待测试")
                result.setText("—")
        role = event["role"]
        state, result = self.rows[role]
        point = event["point"]
        version = {"original": "原始 Skill", "plain": "未加载 Skill"}.get(
            role, f"学完第 {point} 轮的版本" if point else "学习前的版本"
        )
        state.setText(version)
        result.setText(f"答对 {event['hits']} / {event['total']} 题" if "hits" in event else "正在答题…")


class LiveBoard(QWidget):
    """Keep following the latest event unless a completed round was explicitly selected."""
    def __init__(self, plan):
        super().__init__()
        self.plan = plan
        self.previous = {}
        self.rounds = []
        self.state = {}
        self.scoring = False
        self.finished_units = 0
        self.total_units = len(plan.skills) * plan.trials * (2 * plan.limit + 2 + 2 * len(plan.points))
        layout = vbox(self, 0, 12)
        line = row(10)
        self.context = label("", "muted", True)
        line.addWidget(self.context, 1)
        self.selector = QComboBox()
        self.selector.setAccessibleName("查看本次实验已完成的学习轮次")
        self.selector.setMinimumWidth(277)
        self.selector.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.selector.addItem("跟随实时进度")
        self.selector.setEnabled(False)
        self.selector.currentIndexChanged.connect(self.select)
        line.addWidget(self.selector)
        layout.addLayout(line)
        self.content = QStackedWidget()
        self.lesson, self.scores = Lesson(), Scores()
        self.content.addWidget(self.lesson)
        self.content.addWidget(self.scores)
        self.waiting = label("正在准备第一道题…", "muted")
        self.waiting.setAlignment(Qt.AlignCenter)
        self.content.addWidget(self.waiting)
        self.content.setCurrentWidget(self.waiting)
        layout.addWidget(self.content, 1)
        self.latest = button("", self.jump, "link")
        self.latest.hide()
        layout.addWidget(self.latest, 0, Qt.AlignLeft)

    def jump(self):
        self.selector.setCurrentIndex(0 if self.selector.currentIndex() else len(self.rounds))

    def latest_label(self):
        if not self.rounds:
            return
        last = self.rounds[-1]
        text = self.context_text(last)
        if self.selector.currentIndex():
            self.latest.setText("返回实时进度   →")
        else:
            self.latest.setText(f"最近完成    {text}    ·    {last['item']['decision']}     查看本轮  ›")
        self.latest.show()

    def context_text(self, state):
        text = SUBJECTS[state["skill"]]
        if self.plan.trials > 1:
            text += f"   ·   第 {state['trial']}/{self.plan.trials} 次"
        if not state["kind"].startswith("score"):
            text += f"   ·   {ACTORS[state['method']][0]}   ·   第 {state['point']}/{self.plan.limit} 轮"
        return text

    def select(self, index):
        if not self.state or index < 0:
            return
        current = self.rounds[index - 1] if index else self.state
        self.latest_label()
        prefix = "回看   ·   " if index else ("已存记录   ·   " if current["replay"] else "")
        self.context.setText(prefix + self.context_text(current))
        if not index and self.scoring:
            self.content.setCurrentWidget(self.scores)
        else:
            self.content.setCurrentWidget(self.lesson)
            self.lesson.show_state(current)

    def receive(self, event):
        kind = event["kind"]
        self.scoring = kind.startswith("score")
        if self.scoring:
            self.state = event
            self.scores.update_score(event)
        else:
            key = event["skill"], event["trial"], event["method"]
            if kind == "target_start":
                self.state = dict(event, previous=self.previous.get(key, ""))
            current = self.state
            current["kind"] = kind
            current["replay"] = event["replay"]
            if kind in ("target_done", "attempt_done", "test_done"):
                current[kind.split("_")[0]] = event["answer"]
            elif kind == "write_done":
                current.update({k: event[k] for k in ("analysis", "candidate", "error")})
            elif kind == "decision":
                item = current["item"] = event["item"]
                self.previous[key] = item["retained"]
                self.rounds.append(current.copy())
                self.selector.addItem(self.context_text(current).replace("   ·   ", " / ") + "  " + item["decision"])
                self.selector.setEnabled(True)
        if kind in ("decision", "score_done"):
            self.finished_units += 1
        if self.selector.currentIndex() == 0:
            self.select(0)


class Example(QDialog):
    """Hand-written walkthrough only. No study, provider, credential or file access."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("一轮学习示例")
        self.resize(min(880, parent.window().width()-30), min(610, parent.window().height()-15))
        box = vbox(self, 22, 14)
        top = row()
        top.addWidget(label("潮位分区  ·  一轮示例", "section"))
        top.addWidget(label("手写示例，不调用模型", "tag"))
        top.addStretch()
        self.switcher = QComboBox()
        self.switcher.addItems(["影子 A · 基础学习", "影子 B · 带复查"])
        self.switcher.setMinimumWidth(180)
        top.addWidget(self.switcher)
        box.addLayout(top)
        self.lesson = Lesson()
        box.addWidget(self.lesson, 1)
        box.addWidget(divider())
        foot = row()
        self.tip = label("", "muted", True)
        foot.addWidget(self.tip, 1)
        self.back = button("上一步", lambda: self.show_step(self.index-1))
        self.next = button("下一步", self.advance, "primary")
        foot.addWidget(self.back)
        foot.addWidget(self.next)
        box.addLayout(foot)
        self.switcher.currentIndexChanged.connect(lambda _: self.show_step(self.index))
        self.show_step(0)

    def advance(self):
        if self.index < 3:
            self.show_step(self.index+1)
        elif not self.switcher.currentIndex():
            self.switcher.setCurrentIndex(1)
        else:
            self.accept()

    def show_step(self, step):
        self.index = step
        review = bool(self.switcher.currentIndex())
        initial = "读数达到 80 时标为高位，读数在 30 到 79 之间时标为中位。"
        candidate = "读数达到 70 时标为高位，读数在 30 到 69 之间时标为中位。"
        state = dict(method="review" if review else "basic", question="潮位读数是 74，应该标为哪个等级？",
                     previous=initial, target="高位", kind=STEPS[step][0] + "_done")
        if step >= 1:
            state.update(attempt="中位")
        if step >= 2:
            state.update(analysis="影子原来把 74 判成了中位。它尝试把高位的起点从 80 改到 70。", candidate=candidate)
        if step == 3:
            state.update(kind="decision", test="高位", item=dict(
                decision="回退" if review else "采用", retained=initial if review else candidate,
                note=("但旧题 71 从中位变成了高位。答对总数没增加，影子 B 退回旧版。"
                      if review else "新规则在这道题上与目标一致，影子 A 采用新版。")))
        self.lesson.show_state(state)
        self.tip.setText((
            "目标有原始规则，影子只能看到它的答案。",
            "两份答案不同，影子需要重新考虑分界点。",
            "这里只是一次尝试，还要用例题检验。",
            "影子 B 还会检查旧题。" if not review else "这条修改没被保留。下一轮会提醒影子 B 订正旧题。",
        )[step])
        self.back.setEnabled(step > 0)
        self.next.setText("下一步" if step < 3 else ("知道了" if review else "看看影子 B 怎么做"))
