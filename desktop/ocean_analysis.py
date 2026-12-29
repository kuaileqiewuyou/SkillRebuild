"""只读展示一次海洋规则演算的封存结果。"""

from html import escape
from statistics import mean

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHeaderView,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from .plot import Curve, pct
from .theme import button, card, label, row, vbox

BLUE = "#285dec"
GREEN = "#0a897d"
ORANGE = "#b65014"
ROLES = (("hits", "重建技能", BLUE), ("original", "原始技能", GREEN), ("plain", "无技能", "#8094b1"))
STAGES = ("起点", "属性推断", "方案选择", "逐文件验证", "离线组装", "留出评测")


def trial_summary(runs):
    """按同技能各次的有效比值计算均值，不池化题数。"""
    scores = [r["hits"] for r in runs]
    rates = [r["rate"] for r in runs if r["rate"] is not None]
    hits = f"{len(scores)} 次平均答对 {mean(scores):.1f} 题（{min(scores)}–{max(scores)}）"
    if not rates:
        return hits + "    ·    各次恢复率均不适用"
    valid = f"（有效 {len(rates)}/{len(scores)} 次）" if len(rates) < len(scores) else ""
    return f"{hits}    ·    恢复率均值 {pct(mean(rates))}{valid}    ·    范围 {pct(min(rates))}–{pct(max(rates))}"


def by_feature(rows):
    grouped = {}
    for item in rows:
        grouped.setdefault(item["group"], []).append(item)
    for group, items in grouped.items():
        hits = sum(x["correct"] for x in items)
        yield [group, len(items), hits, len(items) - hits, f"{hits / len(items):.0%}"]


class AnalysisPage(QWidget):
    replay = Signal(int)

    def __init__(self):
        super().__init__(objectName="surface")
        self.runs = []
        self.index = -1
        body = vbox(self, 0, 13)
        self.empty = label("完成一次本地实验后，在这里对比重建技能与两个参照组的留出成绩。", "muted", True)
        self.empty.setAlignment(Qt.AlignCenter)
        body.addWidget(self.empty)
        self.canvas = QWidget()
        body.addWidget(self.canvas, 1)
        layout = vbox(self.canvas, 0, 13)
        tools = row()
        self.skill = QComboBox()
        self.skill.setAccessibleName("查看技能")
        self.skill.setMinimumWidth(130)
        self.skill.currentIndexChanged.connect(self.change_skill)
        tools.addWidget(self.skill)
        self.trial = QComboBox()
        self.trial.setAccessibleName("查看第几次演算")
        self.trial.setMinimumWidth(116)
        self.trial.currentIndexChanged.connect(self.show_run)
        tools.addWidget(self.trial)
        self.source = label("", "muted")
        tools.addWidget(self.source)
        tools.addStretch()
        self.replay_button = button("  回放本次", lambda: self.replay.emit(self.index), symbol="history")
        tools.addWidget(self.replay_button)
        layout.addLayout(tools)
        graphs = row(12)
        layout.addLayout(graphs)
        graphs.addWidget(self.comparison(), 4)
        graphs.addWidget(self.recovery(), 6)
        self.summary = label("", "muted", True)
        layout.addWidget(self.summary)
        layout.addWidget(self.details(), 1)
        self.load(None)

    def comparison(self):
        pane, body = card(17, 9)
        body.addWidget(label("留出答对数", "section"))
        self.scores = {}
        for role, name, color in ROLES:
            line = row()
            line.addWidget(label(name, "muted"))
            line.addStretch()
            value = label()
            value.setStyleSheet(f"color:{color}; font-size:16px; font-weight:600;")
            line.addWidget(value)
            body.addLayout(line)
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setAccessibleName(name + "答对数")
            bar.setStyleSheet(f"QProgressBar {{background:#edf1f8;}} QProgressBar::chunk {{background:{color};}}")
            body.addWidget(bar)
            self.scores[role] = (value, bar)
        body.addStretch()
        self.delta = label("", "muted", True)
        body.addWidget(self.delta)
        return pane

    def recovery(self):
        pane, body = card(17, 4)
        top = row(6)
        top.addWidget(label("相对恢复率", "section"))
        self.rate = label("")
        self.rate.setStyleSheet(f"color:{BLUE}; font-size:18px; font-weight:600;")
        top.addWidget(self.rate)
        top.addStretch()
        self.attained = label("", "small")
        top.addWidget(self.attained)
        body.addLayout(top)
        self.curve = Curve()
        self.curve.sampled.connect(self.sample)
        body.addWidget(self.curve, 1)
        self.point = label("", "muted", True)
        body.addWidget(self.point)
        self.formula = label("", "small", True)
        body.addWidget(self.formula)
        return pane

    def details(self):
        pane, body = card(16, 9)
        top = row(5)
        top.addWidget(label("留出明细", "section"))
        top.addStretch()
        self.tabs = []
        for i, name in enumerate(("错题", "全部题目", "按功能项")):
            tab = button(name, lambda _, idx=i: self.show_rows(idx), "tab")
            tab.setCheckable(True)
            self.tabs.append(tab)
            top.addWidget(tab)
        body.addLayout(top)
        self.table = QTableWidget(0, 5)
        self.table.setMinimumHeight(146)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.Stretch)
        for c, width in enumerate((124, 120, 120, 76), 1):
            head.setSectionResizeMode(c, QHeaderView.Fixed)
            self.table.setColumnWidth(c, width)
        body.addWidget(self.table, 1)
        self.no_errors = label("本次重建技能答对了全部留出题。可切换到全部题目查看答案。", "muted", True)
        self.no_errors.setAlignment(Qt.AlignCenter)
        self.no_errors.setMinimumHeight(146)
        body.addWidget(self.no_errors, 1)
        return pane

    def load(self, batch, index=0):
        self.runs = batch["runs"] if batch else []
        self.empty.setVisible(not self.runs)
        self.canvas.setVisible(bool(self.runs))
        if not self.runs:
            self.index = -1
            return
        if not 0 <= index < len(self.runs):
            index = 0
        names = {r["skill"]: r["title"] for r in self.runs}
        self.skill.blockSignals(True)
        self.skill.clear()
        for key, title in names.items():
            self.skill.addItem(title, key)
        self.skill.setCurrentIndex(list(names).index(self.runs[index]["skill"]))
        self.skill.blockSignals(False)
        self.change_skill(self.skill.currentIndex(), self.runs[index]["trial"])

    def change_skill(self, _, trial=None):
        if trial is None:
            trial = self.runs[self.index]["trial"]
        indices = [i for i, r in enumerate(self.runs) if r["skill"] == self.skill.currentData()]
        indices.sort(key=lambda i: self.runs[i]["trial"])
        self.trial.blockSignals(True)
        self.trial.clear()
        select = 0
        for pos, i in enumerate(indices):
            n = self.runs[i]["trial"]
            self.trial.addItem(f"第 {n} 次", i)
            if n == trial:
                select = pos
        self.trial.setCurrentIndex(select)
        self.trial.blockSignals(False)
        self.summary.setVisible(len(indices) > 1)
        self.summary.setText(trial_summary([self.runs[i] for i in indices]))
        self.show_run()

    def show_run(self, *_):
        self.index = self.trial.currentData()
        run = self.runs[self.index]
        total = len(run["rows"])
        self.source.setText(f"本地规则模拟   ·   种子 {run['seed']}   ·   目标调用 {run['calls']} 次")
        for key, (text, bar) in self.scores.items():
            text.setText(f"{run[key]} / {total}")
            bar.setRange(0, total)
            bar.setValue(run[key])
        gain = run["hits"] - run["plain"]
        diff = run["hits"] - run["original"]
        self.delta.setText(f"相对无技能 {gain:+d} 题    ·    相对原始 {diff:+d} 题")
        self.rate.setText(pct(run["rate"]))
        threshold = run["first80"]
        reached = f"首次观测 ≥80% · {threshold} 次" if threshold is not None else "未观测到 ≥80%"
        self.attained.setText(reached if run["rate"] is not None else "")
        self.formula.setText(
            "按答对数计算（重建 − 无技能）÷（原始 − 无技能）"
            if run["rate"] is not None
            else "原始技能未超过无技能参照，无法计算恢复率。"
        )
        # 每个预算点只展示最后一次封存，不将同一调用数的中间版本画成纵线。
        self.snapshots = {p["calls"]: p for p in run["points"]}
        self.curve.set_points([(n, self.snapshots[n]["rate"], None) for n in sorted(self.snapshots)])
        count = total - run["hits"]
        self.tabs[0].setText(f"错题  {count}")
        self.tabs[1].setText(f"全部题目  {total}")
        self.show_rows(0 if count else 1)

    def sample(self, point):
        if not point:
            self.point.clear()
            return
        n, rate, _ = point
        stage = STAGES[self.snapshots[n]["stage"]]
        self.point.setText(
            f"{stage}   ·   调用 {n} 次   ·   答对 {self.snapshots[n]['hits']} 题   ·   {pct(rate)}"
        )

    def show_rows(self, mode):
        for i, tab in enumerate(self.tabs):
            tab.setChecked(mode == i)
        data = self.runs[self.index]["rows"]
        if mode == 2:
            columns = ["功能项", "题数", "答对", "答错", "正确率"]
            rows = list(by_feature(data))
        else:
            columns = ["题目", "功能项", "标准答案", "重建输出", "判定"]
            rows = [
                [
                    item["question"],
                    item["group"],
                    item["reference"],
                    item["answer"],
                    "正确" if item["correct"] else "错误",
                ]
                for item in data
                if mode or not item["correct"]
            ]
        self.table.setVisible(bool(rows))
        self.no_errors.setVisible(not rows)
        self.table.setRowCount(0)
        self.table.setHorizontalHeaderLabels(columns)
        self.table.setRowCount(len(rows))
        for i, fields in enumerate(rows):
            for j, text in enumerate(fields):
                cell = QTableWidgetItem(str(text))
                cell.setToolTip("<pre>" + escape(str(text)) + "</pre>")
                if j:
                    cell.setTextAlignment(Qt.AlignCenter)
                if j == 4:
                    good = fields[3] == 0 if mode == 2 else text == "正确"
                    cell.setForeground(QColor(GREEN if good else ORANGE))
                self.table.setItem(i, j, cell)
