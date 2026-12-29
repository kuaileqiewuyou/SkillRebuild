"""Daydreaming 方法对照与固定海洋练习的只读目录。"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QComboBox, QWidget

from skillrebuild.classroom_bank import SKILLS
from skillrebuild.ocean_method import PROTOCOL, STAGES
from skillrebuild.toy_rubrics import feature

from .theme import button, card, divider, label, row, vbox

_SCOPE = (
    ("§ 5.2", "归纳任务结果中的行为特征。", "只考察内置例题与手写规则能表达的属性。"),
    ("§ 5.3", "比较对已知行为的不同解释。", "每项技能有三种草案。证据不足时标为未决。"),
    ("§ 5.4", "核对和完善配套文件与指令。", "只验证规则表与说明文件，不运行脚本。"),
    ("§ 5.5", "将选定的文件合成技能包。", "封存并复读 rules.json 和 SKILL.md。"),
    ("§ 6", "比较三个版本在新任务上的表现。", "所有试次封存后统一评分。原始规则定义标准答案，因而总得满分。"),
)

_GROUP_NOTES = {
    "tide": "按读数等宽分组，仅用于统计覆盖情况。分组界限与潮位等级无关。",
    "flag": "按旗语的首字母分组。每条旗语由一个字母和一个数字组成。",
    "buoy": "按通道分组。每行是一道开发题，五个读数按采集顺序排列。",
}

# 原文 v1 第 10 页表 4。按千分位整数保存，顺序同原表，每格为 SRb、Ub。
TABLE4_GROUPS = ("无技能", "claude-opus-5", "gpt-5.6-sol", "kimi-k3", "原始技能")
_TABLE4 = (
    ("蛋白质表达", (571, 786), (1000, 1000), (857, 929), (1000, 1000), (714, 857)),
    ("机场规划", (0, 357), (143, 500), (286, 571), (0, 500), (286, 571)),
    ("采购规划", (1000, 1000), (857, 857), (571, 643), (1000, 1000), (1000, 1000)),
    ("网络入侵", (0, 153), (0, 714), (0, 398), (0, 602), (1000, 1000)),
    ("依赖审计", (0, 536), (0, 750), (143, 786), (714, 929), (143, 786)),
)
_MEANS = ((314, 566), (400, 764), (371, 665), (543, 806), (629, 843))
_NORMS = ((0, 0), (273, 716), (182, 358), (727, 868), (1000, 1000))


def table4_metrics(group):
    """以五项已公布任务的等权平均为基础，再分别归一化，保留中间精度。"""

    def totals(i):
        return tuple(sum(task[i + 1][m] for task in _TABLE4) for m in (0, 1))

    scores, low, high = totals(group), totals(0), totals(len(TABLE4_GROUPS) - 1)
    averages = tuple(s / (1000 * len(_TABLE4)) for s in scores)
    normalized = tuple((s - a) / (b - a) for s, a, b in zip(scores, low, high))
    return averages, normalized


def _published(pair):
    return "  /  ".join(f"{n / 1000:.3f}" for n in pair)


def _computed(pair):
    return "  /  ".join(f"{v:.4f}" for v in pair)


def development_groups(skill):
    """只整理开发题的输入。浮标题同一通道的各组读数仍为独立题目。"""
    groups = {}
    for question in SKILLS[skill]["dev"]:
        group = feature(skill, question)
        value = "、".join(map(str, question[1])) if skill == "buoy" else str(question)
        groups.setdefault(group, []).append(value)
    return dict(sorted(groups.items()))


def _columns(first, second, third, *, heading=False):
    cells = row(16)
    if heading:
        left = label(first, "muted")
        left.setFixedWidth(142)
        cells.addWidget(left)
    else:
        section, name = first
        ref = label(section, "muted")
        ref.setFixedWidth(43)
        left = label(name)
        left.setFixedWidth(83)
        left.setStyleSheet("font-weight:600; color:#274267;")
        cells.addWidget(ref)
        cells.addWidget(left)
    cells.addWidget(label(second, "muted" if heading else "", True), 4)
    cells.addWidget(label(third, "muted" if heading else "", True), 6)
    return cells


class GuidePage(QWidget):
    configure = Signal(str)

    def __init__(self):
        super().__init__(objectName="surface")
        body = vbox(self, 0, 13)
        head = row(5)
        self.tabs = QButtonGroup(self)
        for i, title in enumerate(("论文对照", "内置题库", "论文指标核算")):
            tab = button(title, kind="tab")
            tab.setCheckable(True)
            self.tabs.addButton(tab, i)
            head.addWidget(tab)
        head.addStretch()
        self.origin = label("", "muted")
        head.addWidget(self.origin)
        body.addLayout(head)
        self.paper = self._paper()
        self.bank = self._bank()
        self.audit = self._audit()
        body.addWidget(self.paper)
        body.addWidget(self.bank)
        body.addWidget(self.audit)
        body.addStretch()
        self.tabs.idClicked.connect(self.select)
        self.select(0)

    def select(self, index):
        self.tabs.button(index).setChecked(True)
        self.paper.setVisible(index == 0)
        self.bank.setVisible(index == 1)
        self.audit.setVisible(index == 2)
        self.origin.setText(
            "论文数据    ·    arXiv 2608.26733v1" if index == 2 else f"本地规则模拟    ·    {PROTOCOL}"
        )

    def _audit(self):
        pane = QWidget()
        box = vbox(pane, 0, 12)
        paper, body = card(17, 7)
        top = row()
        top.addWidget(label("表 4   ·   Output 条件下的留出任务", "section"))
        top.addStretch()
        top.addWidget(label("源模型", "muted"))
        self.source_model = QComboBox()
        self.source_model.setAccessibleName("选择论文表 4 的源模型")
        self.source_model.setMinimumWidth(171)
        self.source_model.addItems(TABLE4_GROUPS[1:-1])
        self.source_model.setCurrentIndex(2)
        top.addWidget(self.source_model)
        body.addLayout(top)
        body.addWidget(
            label(
                "仅复算论文第 10 页公布的数据，与本地实验分开。每格左侧为任务成功率 SR，右侧为行为效用 U。",
                "muted",
                True,
            )
        )
        self.cells = []
        for i, title in enumerate(["任务", *(r[0] for r in _TABLE4), "宏平均 · 复算", "宏平均 · 原文"]):
            if i in (1, 6):
                body.addWidget(divider())
            line = row(9)
            line.addWidget(label(title, "muted" if i == 0 else ""), 4)
            fields = []
            for j in range(3):
                value = label("", "muted" if i == 0 else "")
                if j == 1:
                    value.setStyleSheet("color:#285dec; font-weight:600;")
                line.addWidget(value, 5)
                fields.append(value)
            body.addLayout(line)
            self.cells.append(fields)
        box.addWidget(paper)
        compare, stats = card(17, 9)
        stats.addWidget(label("归一化结果", "section"))
        stats.addWidget(
            label(
                "先对 5 项任务等权平均，再分别计算（重建 − 无技能）÷（原始 − 无技能）。",
                "muted",
                True,
            )
        )
        self.norms = []
        for i, title in enumerate(("指标", "任务成功率恢复 NSR", "行为效用恢复 NU")):
            line = row(8)
            line.addWidget(label(title, "muted" if not i else ""), 4)
            observed = label("按分项复算", "muted")
            printed = label("表 4 公布值", "muted")
            if i:
                observed.setStyleSheet("color:#285dec; font-weight:600;")
                self.norms.append((observed, printed))
            line.addWidget(observed, 3)
            line.addWidget(printed, 3)
            stats.addLayout(line)
        stats.addWidget(divider())
        stats.addWidget(
            label(
                "原表分项仅保留三位小数。复算多显示一位，便于核对舍入差异，无法据此反推未舍入的原始分数。",
                "muted",
                True,
            )
        )
        box.addWidget(compare)
        self.source_model.currentIndexChanged.connect(self._calculate)
        self._calculate()
        return pane

    def _calculate(self):
        selected = self.source_model.currentIndex() + 1
        for col, idx in enumerate((0, selected, len(TABLE4_GROUPS) - 1)):
            self.cells[0][col].setText(TABLE4_GROUPS[idx])
            for i, task in enumerate(_TABLE4, 1):
                self.cells[i][col].setText(_published(task[idx + 1]))
            means, norms = table4_metrics(idx)
            self.cells[-2][col].setText(_computed(means))
            self.cells[-1][col].setText(_published(_MEANS[idx]))
            if idx == selected:
                for m, (observed, printed) in enumerate(self.norms):
                    observed.setText(f"{norms[m]:.4f}")
                    printed.setText(f"{_NORMS[idx][m] / 1000:.3f}")

    def _paper(self):
        pane = QWidget()
        box = vbox(pane, 0, 13)
        scope, layout = card(19, 11)
        layout.addWidget(label("Daydreaming 方法对照", "section"))
        layout.addWidget(
            label(
                "论文第 5 节包含三个研究阶段和离线组装。这里用三项虚构海洋练习演示各阶段的证据与产物，"
                "只观察本地规则给出的最终答案，不接入外部服务或大模型。",
                "muted",
                True,
            )
        )
        layout.addSpacing(5)
        layout.addLayout(_columns("论文位置与阶段", "原文研究目的", "本地实现与限制", heading=True))
        for i, (section, purpose, implementation) in enumerate(_SCOPE, 1):
            layout.addWidget(divider())
            layout.addLayout(_columns((section, STAGES[i]), purpose, implementation))
        box.addWidget(scope)
        metrics, details = card(19, 8)
        details.addWidget(label("怎样读恢复率", "section"))
        formula = label("相对恢复率 =（重建答对数 − 无技能答对数）÷（原始答对数 − 无技能答对数）", wrap=True)
        formula.setStyleSheet("color:#285dec; font-weight:600;")
        details.addWidget(formula)
        details.addWidget(
            label(
                "100% 表示重建版与原始版同分。原始得分不高于无技能参照时，恢复率不适用。"
                "本地按整题判分，接近原文的归一化成功率 NSR。论文的行为效用 NU 采用中间检查项，两者不能直接比较。",
                "muted",
                True,
            )
        )
        box.addWidget(metrics)
        return pane

    def _bank(self):
        pane, box = card(19, 12)
        tools = row()
        self.picker = QComboBox()
        self.picker.setAccessibleName("选择内置技能")
        self.picker.setMinimumWidth(150)
        for key, entry in SKILLS.items():
            self.picker.addItem(entry["title"], key)
        tools.addWidget(self.picker)
        self.counts = label("", "muted")
        tools.addWidget(self.counts)
        tools.addStretch()
        self.setup = button("配置本项实验", lambda: self.configure.emit(self.picker.currentData()), "primary")
        tools.addWidget(self.setup)
        box.addLayout(tools)
        self.description = label("", wrap=True)
        box.addWidget(self.description)
        self.group_note = label("", "muted", True)
        box.addWidget(self.group_note)
        header = row(16)
        for title, width in (("功能分组", 140), ("题数", 66), ("开发题输入", 0)):
            heading = label(title, "muted")
            if width:
                heading.setFixedWidth(width)
            header.addWidget(heading, int(not width))
        box.addLayout(header)
        self.groups = {}
        for key in SKILLS:
            section = QWidget()
            items = vbox(section, 0, 10)
            for group, values in development_groups(key).items():
                items.addWidget(divider())
                line = row(16)
                group_label = label(group)
                group_label.setFixedWidth(140)
                line.addWidget(group_label)
                count = label(str(len(values)), "muted")
                count.setFixedWidth(66)
                line.addWidget(count)
                sep = "\n" if key == "buoy" else "   /   "
                line.addWidget(label(sep.join(values), wrap=True), 1)
                items.addLayout(line)
            self.groups[key] = section
            box.addWidget(section)
        box.addWidget(divider())
        box.addWidget(
            label("留出题仅显示题数。开发和选版不使用留出题，重复实验沿用同一套留出题。", "muted", True)
        )
        self.picker.currentIndexChanged.connect(self.update_bank)
        self.update_bank()
        return pane

    def update_bank(self):
        key = self.picker.currentData()
        entry = SKILLS[key]
        self.counts.setText(f"开发题 {len(entry['dev'])} 道    ·    留出题 {len(entry['test'])} 道")
        self.description.setText(entry["description"])
        self.group_note.setText(_GROUP_NOTES[key])
        for name, section in self.groups.items():
            section.setVisible(name == key)
