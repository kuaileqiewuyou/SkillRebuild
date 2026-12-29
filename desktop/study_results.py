"""已封存的模型实验结果。汇总使用整个批次，曲线和原始答卷按试次查看。"""

import itertools
import json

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
        self.category = QComboBox()
        self.category.setAccessibleName("按任务查看汇总与逐题答卷")
        self.category.currentIndexChanged.connect(self.change_category)
        header.addWidget(self.category)
        body.addLayout(header)
        self.scope = label("", "muted", True)
        body.addWidget(self.scope)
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
        self.u_title = label("字段通过率 U", "muted")
        for i, heading in enumerate((label("实验组", "muted"), label("整题通过率 SR", "muted"), self.u_title)):
            grid.addWidget(heading, 0, i, Qt.AlignRight if i else Qt.AlignLeft)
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
        self.interval = label("", "muted", True)
        self.interval.setToolTip("按任务分层、按题目配对重采样。同一题的重复作答一起抽取。")
        body.addWidget(self.interval)
        self.note = label("", "small", True)
        body.addWidget(self.note)

    def chart_section(self, body):
        header = row()
        self.chart_title = label("重建表现", "section")
        header.addWidget(self.chart_title)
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
        self.parts = QWidget()
        steps = row(2)
        steps.setContentsMargins(0, 0, 0, 0)
        self.parts.setLayout(steps)
        self.part_tabs = {}
        for key, title in (
            ("action", "操作单"),
            ("state", "执行结果"),
            ("behavior", "行为检查"),
            ("text", "最终答卷"),
        ):
            tab = button(title, lambda _, selected=key: self.select_part(selected), "tab")
            tab.setCheckable(True)
            self.part_tabs[key] = tab
            steps.addWidget(tab)
        body.addWidget(self.parts)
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
        self.batch = batch or {}
        self.multi = self.batch.get("task") == "fulfillment"
        self.trials = (batch or {}).get("trials", [])
        self.empty.setVisible(not self.trials)
        self.panel.setVisible(bool(self.trials))
        self.trial.blockSignals(True)
        self.trial.clear()
        for i, trial in enumerate(self.trials, 1):
            title = f"重建 {i}" if self.multi else f"第 {i} 次"
            self.trial.addItem(f"{title}  ·  种子 {trial['seed']}")
        self.trial.blockSignals(False)
        self.category.blockSignals(True)
        self.category.clear()
        if self.multi:
            self.category.addItem("全部任务", None)
            for name in batch["by_task"]:
                self.category.addItem(name, name)
        self.category.blockSignals(False)
        for widget in (self.category, self.scope, self.parts):
            widget.setVisible(self.multi)
        self.u_title.setText("行为效用 U" if self.multi else "字段通过率 U")
        self.chart_title.setText("重建表现 · 全部任务" if self.multi else "重建表现")
        self.trial.setMinimumWidth(216 if self.multi else 176)
        self.question.setMinimumWidth(226 if self.multi else 168)
        self.category.setMinimumWidth(132)
        self.answer.setFixedHeight(195 if self.multi else 153)
        self.part = "text"
        for key, tab in self.part_tabs.items():
            tab.setChecked(key == self.part)
        if not self.trials:
            self.answer.clear()
            self.curve.set_points([])
            return
        targets = sum(t["target_calls"] for t in self.trials)
        self.count.setText(
            f"目标调用 {targets} 次"
            if self.multi
            else f"共 {len(self.trials)} 次实验    ·    目标调用 {targets} 次"
        )
        self.usage.setText(usage_text(batch))
        self.show_summary()
        self.show_trial(0)

    def change_category(self, _index):
        self.show_summary()
        self.show_trial(self.trial.currentIndex())

    def filtered(self, trial):
        category = self.category.currentData()
        return [r for r in trial["rows"] if category is None or r["category"] == category]

    def show_summary(self):
        category = self.category.currentData()
        summary = self.batch["summary"] if category is None else self.batch["by_task"][category]
        rows = [r for t in self.trials for r in self.filtered(t)]
        if self.multi:
            count = len({r["question"] for r in rows})
            self.scope.setText(
                f"{count} 道独立题  ·  {len(self.trials)} 次重建  ·  每题每轮评测 {self.batch['eval_repeats']} 次  ·  每组 {len(rows)} 份答卷"
            )
        for (group, metric), value in self.scores.items():
            score = pct(summary[group][metric])
            if metric == "sr":
                hits = sum(all(r[group]["checks"].values()) for r in rows)
                score = f"{hits}/{len(rows)}  ·  {score}"
            value.setText(score)
        for metric, value in self.rates.items():
            value.setText(f"{metric.upper()}  {pct(summary[metric])}")
        intervals = self.batch.get("intervals") if self.multi and category is None else None
        self.interval.setVisible(bool(intervals))
        if intervals:
            spans = []
            for metric in ("sr", "u"):
                low, high = intervals[metric]
                spans.append(f"{metric.upper()}  {100 * low:+.1f} 至 {100 * high:+.1f}")
            self.interval.setText("重建减无技能的 95% 区间（百分点）\n" + "      ·      ".join(spans))
        note = "SR 按整题计分，U 按输出字段计分。"
        if self.multi:
            note = "SR 看最终答卷，U 看执行中的行为检查。"
            if category is None:
                note += "先分任务计分，再等权平均。"
        note += "恢复率 =（重建 − 无技能）÷（原始 − 无技能）。"
        if any(summary[k] is None for k in self.rates):
            note += "原始技能没有提升的指标不计算恢复率。"
        if any((summary[k] or 0) > 1 for k in self.rates):
            note += "重建组在这批题上得分高于原始组时，恢复率会超过 100%。"
        self.note.setText(note)

    def show_trial(self, index):
        if index < 0:
            return
        trial = self.trials[index]
        snapshots = trial.get("checkpoints", [])
        same = [
            f"{a['calls']}→{b['calls']}" for a, b in itertools.pairwise(snapshots) if a["digest"] == b["digest"]
        ]
        suffix = (
            " 次调用间保留了原版本，仅评测最终封存版。" if self.multi else " 次调用间文件未变，属于重复测量。"
        )
        self.changes.setText("、".join(same) + suffix if same else "")
        self.changes.setVisible(bool(same))
        points = sorted(trial["points"], key=lambda p: p["calls"])
        self.curve.setVisible(len(points) > 1)
        self.curve.set_points([(p["calls"], p["sr"], p["u"]) for p in points])
        rows = self.filtered(trial)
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
        self.answers = self.filtered(self.trials[self.trial.currentIndex()])
        numbers = {}
        for i, item in enumerate(self.answers, 1):
            checks = item[group]["checks"]
            if self.multi:
                number = numbers.setdefault(item["question"], len(numbers) + 1)
                self.question.addItem(f"{item['category']} · 第{number}题 · 评测 {item['repeat']}")
            else:
                self.question.addItem(f"第 {i} 题   ·   {sum(checks.values())}/{len(checks)} 项")
        self.question.setCurrentIndex(index)
        self.question.blockSignals(False)
        self.show_answer(self.question.currentIndex())

    def select_part(self, part):
        self.part = part
        for key, tab in self.part_tabs.items():
            tab.setChecked(key == part)
        self.show_answer(self.question.currentIndex())

    def show_answer(self, index):
        if index < 0:
            self.verdict.setText("没有答卷")
            self.answer.clear()
            return
        item = self.answers[index]
        response = item[self.group]
        failed = [name for name, passed in response["checks"].items() if not passed]
        if self.multi:
            behavior = response["behavior"]
            passed = sum(behavior.values())
            outcome = "整题未通过" if failed else "整题通过"
            self.verdict.setText(f"{outcome}   ·   行为 {passed}/{len(behavior)} 项")
            self.verdict.setStyleSheet(
                f"color:{'#ad4c15' if failed or passed < len(behavior) else TEAL}; font-size:13px;"
            )
            if self.part == "behavior":
                detail = "\n".join(f"{'通过' if ok else '未通过'}    {name}" for name, ok in behavior.items())
            elif self.part == "state":
                detail = json.dumps(response["state"], ensure_ascii=False, indent=2)
            elif self.part == "action":
                detail = f"操作单\n{response['action']}\n\n题面\n{item['question']}"
            else:
                miss = f"\n未通过字段    {'、'.join(failed)}" if failed else ""
                detail = f"{GROUPS[self.group]}的最终答卷\n{response['text'] or '（空响应）'}{miss}\n\n题面\n{item['question']}"
            self.answer.setPlainText(detail)
            return
        self.verdict.setText("未通过  " + "、".join(failed) if failed else "检查项全部通过")
        self.verdict.setStyleSheet(f"color:{'#ad4c15' if failed else TEAL}; font-size:13px;")
        self.answer.setPlainText(
            f"{item['question']}\n\n{GROUPS[self.group]}的原始返回\n{response['text'] or '（空响应）'}"
        )
