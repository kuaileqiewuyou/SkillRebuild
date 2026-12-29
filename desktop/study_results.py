"""已封存的模型实验结果。汇总使用整个批次，曲线和原始答卷按试次查看。"""

import itertools

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QGridLayout, QPlainTextEdit, QWidget

from .plot import BLUE, TEAL, Curve, pct
from .theme import button, card, divider, label, row, vbox

GROUPS = {"plain": "无技能", "rebuilt": "重建技能", "original": "原始技能"}


def usage_text(batch):
    requests = batch.get("usage", [])
    if batch.get("status", "completed") != "completed":
        return f"已记录 {len(requests)} 条响应    ·    费用记录不完整"
    counts = [req.get("total_tokens") for req in requests]
    tokens = f"{sum(counts):,}" if counts and None not in counts else "未知"
    amount = batch.get("cost")
    if amount is None and batch.get("estimated_cny"):
        low, high = batch["estimated_cny"]
        price = f"¥{low:.4f}–{high:.4f}"
    elif amount is None:
        price = "未知"
    elif 0 < amount < 0.000001:
        price = "不足 0.000001 美元"
    else:
        price = f"{amount:.6f}".rstrip("0").rstrip(".") + " 美元"
    return f"模型请求 {len(requests):,} 次    ·    Token 总数 {tokens}    ·    费用估算 {price}"


class StudyResults(QWidget):
    def __init__(self):
        super().__init__()
        self.trials = []
        box = vbox(self)
        self.empty = label("完成评测后，这里将显示三组成绩和逐题答卷。", "muted", True)
        box.addWidget(self.empty)
        self.panel, body = card(16, 9)
        box.addWidget(self.panel)
        box.addStretch()
        header = row()
        header.addWidget(label("留出评测", "section"))
        header.addStretch()
        self.count = label("", "muted")
        header.addWidget(self.count)
        body.addLayout(header)
        self.summary_grid(body)
        self.usage = label("", "muted", True)
        body.addWidget(self.usage)
        body.addWidget(divider())
        self.chart_section(body)
        body.addWidget(divider())
        self.answer_section(body)
        self.load(None)

    def summary_grid(self, body):
        grid = QGridLayout()
        grid.setVerticalSpacing(7)
        grid.setHorizontalSpacing(12)
        for i, title in enumerate(("实验组", "整题通过率 SR", "字段通过率 U")):
            grid.addWidget(label(title, "muted"), 0, i, Qt.AlignRight if i else Qt.AlignLeft)
            grid.setColumnStretch(i, 1)
        self.scores = {}
        for i, (key, title) in enumerate(GROUPS.items(), 1):
            grid.addWidget(label(title), i, 0)
            for j, metric in enumerate(("sr", "u"), 1):
                value = label()
                if key == "rebuilt":
                    value.setStyleSheet(f"color:{BLUE}; font-size:16px; font-weight:600")
                grid.addWidget(value, i, j, Qt.AlignRight)
                self.scores[key, metric] = value
        grid.addWidget(divider(), 4, 0, 1, 3)
        grid.addWidget(label("相对恢复率"), 5, 0)
        self.rates = {}
        for i, key in enumerate(("nsr", "nu"), 1):
            value = label()
            value.setStyleSheet("font-weight:600;")
            grid.addWidget(value, 5, i, Qt.AlignRight)
            self.rates[key] = value
        body.addLayout(grid)
        self.note = label("", "small", True)
        body.addWidget(self.note)

    def chart_section(self, body):
        header = row()
        header.addWidget(label("重建表现", "section"))
        header.addStretch()
        self.trial = QComboBox()
        self.trial.setAccessibleName("查看试次的曲线和答卷")
        self.trial.currentIndexChanged.connect(self.show_trial)
        header.addWidget(self.trial)
        body.addLayout(header)
        legend = row(12)
        self.calls = label("", "muted")
        legend.addWidget(self.calls)
        legend.addStretch()
        self.sr, self.u = label(), label()
        for value, color in ((self.sr, BLUE), (self.u, TEAL)):
            value.setStyleSheet(f"color:{color}; font-size:13px; font-weight:600")
            legend.addWidget(value)
        body.addLayout(legend)
        self.curve = Curve()
        self.curve.setFixedHeight(157)
        self.curve.setAccessibleName("横轴为目标调用次数，蓝线为任务成功率，绿线为行为效用")
        self.curve.sampled.connect(self.show_point)
        body.addWidget(self.curve)
        self.changes = label("", "small", True)
        body.addWidget(self.changes)

    def answer_section(self, body):
        header = row(3)
        header.addWidget(label("逐题答卷", "section"))
        header.addStretch()
        self.tabs = {}
        for key, title in GROUPS.items():
            tab = button(title, lambda _, group=key: self.show_group(group), "tab")
            tab.setCheckable(True)
            self.tabs[key] = tab
            header.addWidget(tab)
        body.addLayout(header)
        line = row()
        self.question = QComboBox()
        self.question.setAccessibleName("选择留出题")
        self.question.currentIndexChanged.connect(self.show_answer)
        line.addWidget(self.question)
        self.verdict = label("", "muted", True)
        line.addWidget(self.verdict, 1)
        body.addLayout(line)
        self.answer = QPlainTextEdit()
        self.answer.setAccessibleName("题目与所选实验组的原始返回")
        self.answer.setReadOnly(True)
        self.answer.setFixedHeight(153)
        self.answer.setStyleSheet(
            "QPlainTextEdit {background:#f7f9fc; border:1px solid #e5ebf3; border-radius:8px;"
            "padding:7px; font-size:13px; selection-background-color:#285dec; selection-color:white;}"
        )
        body.addWidget(self.answer)

    def load(self, batch):
        self.trials = (batch or {}).get("trials", [])
        self.empty.setVisible(not self.trials)
        self.panel.setVisible(bool(self.trials))
        self.trial.blockSignals(True)
        self.trial.clear()
        for i, trial in enumerate(self.trials, 1):
            self.trial.addItem(f"第 {i} 次   ·   种子 {trial['seed']}")
        self.trial.blockSignals(False)
        if not self.trials:
            self.answer.clear()
            self.curve.set_points([])
            return
        summary = batch["summary"]
        targets = sum(t["target_calls"] for t in self.trials)
        self.count.setText(f"共 {len(self.trials)} 次实验    ·    目标调用 {targets} 次")
        for (group, metric), value in self.scores.items():
            score = pct(summary[group][metric])
            if metric == "sr":
                rows = [r for t in self.trials for r in t["rows"]]
                hits = sum(all(r[group]["checks"].values()) for r in rows)
                score = f"{hits}/{len(rows)}  ·  {score}"
            value.setText(score)
        for metric, value in self.rates.items():
            value.setText(f"{metric.upper()}  {pct(summary[metric])}")
        note = "SR 按整题计分，U 按输出字段计分。恢复率 =（重建 − 无技能）÷（原始 − 无技能）。"
        if any(summary[k] is None for k in self.rates):
            note += "原始技能没有提升的指标不计算恢复率。"
        if any((summary[k] or 0) > 1 for k in self.rates):
            note += "重建组在这批题上得分高于原始组时，恢复率会超过 100%。"
        self.note.setText(note)
        self.usage.setText(usage_text(batch))
        self.show_trial(0)

    def show_trial(self, index):
        if index < 0:
            return
        trial = self.trials[index]
        snapshots = trial.get("checkpoints", [])
        same = [
            f"{a['calls']}→{b['calls']}" for a, b in itertools.pairwise(snapshots) if a["digest"] == b["digest"]
        ]
        self.changes.setText("、".join(same) + " 次调用间文件未变，属于重复测量。" if same else "")
        self.changes.setVisible(bool(same))
        points = sorted(trial["points"], key=lambda p: p["calls"])
        self.curve.setVisible(len(points) > 1)
        self.curve.set_points([(p["calls"], p["sr"], p["u"]) for p in points])
        rows = trial["rows"]
        first_error = next((i for i, r in enumerate(rows) if not all(r["rebuilt"]["checks"].values())), 0)
        self.show_group("rebuilt", first_error)

    def show_point(self, point):
        if point:
            calls, sr, utility = point
            detail = "    ·    单个观测点" if len(self.curve.points) == 1 else ""
            self.calls.setText(f"目标调用 {calls} 次{detail}")
            self.sr.setText(f"●  SR {pct(sr)}")
            self.u.setText(f"●  U {pct(utility)}")
        else:
            self.calls.setText("没有已评测的观测点")
            self.sr.clear()
            self.u.clear()

    def show_group(self, group, index=None):
        self.group = group
        for key, tab in self.tabs.items():
            tab.setChecked(key == group)
        if index is None:
            index = self.question.currentIndex()
        self.question.blockSignals(True)
        self.question.clear()
        for i, item in enumerate(self.trials[self.trial.currentIndex()]["rows"], 1):
            checks = item[group]["checks"]
            self.question.addItem(f"第 {i} 题   ·   {sum(checks.values())}/{len(checks)} 项")
        self.question.setCurrentIndex(index)
        self.question.blockSignals(False)
        self.show_answer(self.question.currentIndex())

    def show_answer(self, index):
        if index < 0:
            self.verdict.setText("没有答卷")
            self.answer.clear()
            return
        item = self.trials[self.trial.currentIndex()]["rows"][index]
        response = item[self.group]
        failed = [name for name, passed in response["checks"].items() if not passed]
        self.verdict.setText("未通过  " + "、".join(failed) if failed else "检查项全部通过")
        self.verdict.setStyleSheet(f"color:{'#ad4c15' if failed else TEAL}; font-size:13px;")
        self.answer.setPlainText(
            f"{item['question']}\n\n{GROUPS[self.group]}的原始返回\n{response['text'] or '（空响应）'}"
        )
