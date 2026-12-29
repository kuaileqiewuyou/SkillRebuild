"""在同一批次内对照最终答对数与各次观测的相对恢复率。"""

from dataclasses import dataclass
import math
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QLinearGradient
from PySide6.QtWidgets import QButtonGroup, QFrame, QVBoxLayout, QWidget

from .art import MUTED
from .theme import button, divider, label, row, vbox
from . import history

BLUE = "#285dec"
TEAL = "#087e72"
SCORE_ROLES = {
    "original": ("目标 Agent", "#7253CE", "#f4f0ff"),
    "basic": ("影子 A", BLUE, "#eef4ff"),
    "review": ("影子 B", TEAL, "#e9f8f5"),
    "plain": ("无技能对照", "#53627a", "#f2f5f9"),
}


@dataclass(frozen=True)
class FinalScores:
    hits: dict[str, int]
    total: int
    trials: int
    eligible: int


def final_scores(batch, *, check_curve=False):
    """每个技能都须有齐全的题序和角色。不能把缺项、无效答卷或旧规则模拟当作零分。"""
    if not batch or not batch.complete or batch.mode not in ("pilot", "full"):
        return {}
    path = batch.folder / "评分汇总.csv"
    if path.is_symlink() or not path.is_file():
        return {}
    pilot = batch.mode == "pilot"
    trials, count = (1, 6) if pilot else (3, 24)
    selected = "tide" if pilot else batch.only_skill
    skills = (selected,) if selected else tuple(history._SKILLS)
    table = {}
    try:
        # 有曲线时，同一题序的四个最终答对数还须与逐题记录一致。
        details = history._model_hits(batch) if check_curve else None
        for row in history._rows(path):
            skill, trial, role = row["技能"], int(row["重复序号"]), row["角色"]
            hits = int(row["答对"])
            key = skill, trial, role
            if (key in table or skill not in skills or role not in SCORE_ROLES
                    or not 1 <= trial <= trials or int(row["总题数"]) != count or not 0 <= hits <= count):
                return {}
            if "题序种子" in row and int(row["题序种子"]) != batch.seed + trial - 1:
                return {}
            if details is not None:
                point = 0 if role in ("original", "plain") else batch.limit
                if details[history._SKILLS[skill], trial, role, point] != hits:
                    return {}
            table[key] = hits
        if len(table) != len(skills) * trials * len(SCORE_ROLES):
            return {}
        order = range(1, trials + 1)
        return {
            history._SKILLS[s]: FinalScores(
                {role: sum(table[s, t, role] for t in order) for role in SCORE_ROLES},
                count * trials,
                trials,
                sum(table[s, t, "original"] > table[s, t, "plain"] for t in order),
            ) for s in skills
        }
    except history._READ_ERRORS:
        return {}


def pct(x):
    return "不适用" if x is None else f"{x:.2%}"


class Curve(QWidget):
    sampled = Signal(object)

    def __init__(self):
        super().__init__()
        self.points = []
        self.active = None
        self.setMouseTracking(True)
        self.setMinimumSize(320, 157)
        self.setAccessibleName("横轴为向目标提问的次数，纵轴为相对恢复率")

    def set_points(self, points):
        self.points = points
        self.active = None
        self.sampled.emit(points[-1] if points else None)
        self.update()

    def plot_rect(self):
        return QRectF(59, 15, self.width() - 80, self.height() - 43)

    def mouseMoveEvent(self, event):
        if self.points:
            box = self.plot_rect()
            x = (event.position().x() - box.left()) / box.width() * self.points[-1][0]
            self.active = min(self.points, key=lambda p: abs(p[0] - x))
            self.sampled.emit(self.active)
            self.update()

    def leaveEvent(self, event):
        self.active = None
        if self.points:
            self.sampled.emit(self.points[-1])
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setFont(QFont("Segoe UI", 9))
            vals = [v for t in self.points for v in t[1:] if v is not None]
            if not vals:
                p.setPen(QColor(MUTED))
                p.drawText(self.rect(), Qt.AlignCenter, "暂无可计算的恢复率")
                return
            r = self.plot_rect()
            low, high = min(0, min(vals)), max(1, max(vals))
            step = next(
                s for s in (0.2, 0.25, 0.5, 1, 2, 5, 10, 20, 50, 100, 1000) if (high - low) / s <= 6.2
            )
            first, last = math.floor(low / step), math.ceil(high / step)

            def x(n):
                return r.left() + r.width() * n / max(1, self.points[-1][0])

            def y(v):
                return r.bottom() - r.height() * (v / step - first) / (last - first)

            for i in range(first, last + 1):
                line_y = y(i * step)
                target = math.isclose(i * step, 0.8)
                p.setPen(
                    QPen(
                        QColor("#b2bfda" if target else "#e6ecf4"),
                        1,
                        Qt.DashLine if target else Qt.SolidLine,
                    )
                )
                p.drawLine(QPointF(r.left(), line_y), QPointF(r.right(), line_y))
                p.setPen(QColor(MUTED))
                p.drawText(
                    QRectF(0, line_y - 10, 50, 20), Qt.AlignRight | Qt.AlignVCenter, f"{i * step:.0%}"
                )
            for n, *_ in self.points:
                p.drawText(QRectF(x(n) - 16, r.bottom() + 6, 32, 20), Qt.AlignCenter, str(n))
            if self.active:
                xp = x(self.active[0])
                p.setPen(QPen(QColor("#97a6c4"), 1, Qt.DashLine))
                p.drawLine(QPointF(xp, r.top()), QPointF(xp, r.bottom()))
            for index, color in ((1, BLUE), (2, TEAL)):
                segment = []
                for item in self.points + [None]:
                    if item is not None and item[index] is not None:
                        segment.append(QPointF(x(item[0]), y(item[index])))
                        continue
                    if not segment:
                        continue
                    line = QPainterPath(segment[0])
                    for point in segment[1:]:
                        line.lineTo(point)
                    area = QPainterPath(line)
                    area.lineTo(segment[-1].x(), r.bottom())
                    area.lineTo(segment[0].x(), r.bottom())
                    gradient = QLinearGradient(0, r.top(), 0, r.bottom())
                    gradient.setColorAt(0, QColor("#19" + color[1:]))
                    gradient.setColorAt(1, QColor("#01" + color[1:]))
                    p.fillPath(area, gradient)
                    p.setPen(QPen(QColor(color), 2.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                    p.setBrush(Qt.NoBrush)
                    p.drawPath(line)
                    p.setBrush(QColor("white"))
                    for point in segment:
                        size = (3.25 if index == 1 else 2.5) + (
                            1.8 if self.active and x(self.active[0]) == point.x() else 0
                        )
                        p.drawEllipse(point, size, size)
                    segment.clear()


class ResultPlot(QFrame):
    details = Signal(object)
    replay = Signal(object)

    def __init__(self):
        super().__init__(objectName="card")
        body = vbox(self, 18, 7)
        header = row()
        header.addWidget(label("实验结果", "section"))
        self.mode = label("", "tag")
        header.addWidget(self.mode)
        self.time = label("", "small")
        header.addWidget(self.time)
        header.addStretch()
        self.replay_button = button("  学习回放", lambda: self.replay.emit(self.batch), "link", "history", BLUE)
        header.addWidget(self.replay_button)
        self.detail = button("查看记录  ›", lambda: self.details.emit(self.batch), "link")
        header.addWidget(self.detail)
        body.addLayout(header)
        self.empty = label("运行一次实验后，这里会显示两种方法在各观测点的平均恢复率。", "muted", True)
        self.empty.setAlignment(Qt.AlignCenter)
        body.addWidget(self.empty, 1)
        self.canvas = QWidget()
        layout = vbox(self.canvas, 0, 7)
        tabs = row(6)
        self.skills = QButtonGroup(self)
        for i in range(3):
            tab = button("", kind="tab")
            tab.setCheckable(True)
            self.skills.addButton(tab, i)
            tabs.addWidget(tab)
        self.skills.idClicked.connect(self.select)
        tabs.addStretch()
        self.score_title = label("", "muted")
        tabs.addWidget(self.score_title)
        layout.addLayout(tabs)
        self.score_strip = QWidget()
        strip = row(9)
        strip.setContentsMargins(0, 0, 0, 0)
        self.score_strip.setLayout(strip)
        self.score_labels = {}
        for role, (name, color, tint) in SCORE_ROLES.items():
            tile = QFrame(objectName="score")
            tile.setStyleSheet(f"QFrame#score {{ background:{tint}; border-radius:8px; }}")
            block = row(4)
            block.setContentsMargins(11, 7, 11, 7)
            tile.setLayout(block)
            title = label(name)
            title.setStyleSheet(f"color:{color};font-size:13px;")
            block.addWidget(title)
            block.addStretch()
            value = label()
            value.setStyleSheet(f"color:{color};font-family:'Segoe UI';font-size:18px;font-weight:600;")
            block.addWidget(value)
            self.score_labels[role] = value
            strip.addWidget(tile, 1)
        layout.addWidget(self.score_strip)
        self.explanation = label("", "muted", True)
        layout.addWidget(self.explanation)
        self.chart = QWidget()
        center = row(16)
        center.setContentsMargins(0, 0, 0, 0)
        self.chart.setLayout(center)
        self.curve = Curve()
        self.curve.sampled.connect(self.legend)
        center.addWidget(self.curve, 1)
        center.addWidget(divider(True))
        side = QVBoxLayout()
        side.setSpacing(3)
        self.point = label("", "muted")
        side.addStretch()
        side.addWidget(self.point)
        self.values = []
        self.series_names = []
        for title, color in (("逐轮更新", BLUE), ("历史复查", TEAL)):
            side.addSpacing(7)
            key = row(6)
            dot = label()
            dot.setFixedSize(9, 9)
            dot.setStyleSheet(f"background:{color}; border-radius:4px;")
            key.addWidget(dot)
            self.series_names.append(label(title, "muted"))
            key.addWidget(self.series_names[-1])
            key.addStretch()
            side.addLayout(key)
            val = label("", "value")
            val.setStyleSheet(f"color:{color};")
            self.values.append(val)
            side.addWidget(val)
        side.addStretch()
        side.addStrut(140)
        center.addLayout(side)
        layout.addWidget(self.chart, 1)
        body.addWidget(self.canvas, 1)
        self.load(None)

    def load(self, batch):
        self.batch = batch
        self.data = history.curves(batch) if batch else {}
        self.finals = final_scores(batch, check_curve=bool(self.data))
        self.curve.set_points([])
        self.mode.setVisible(batch is not None)
        self.detail.setVisible(batch is not None)
        self.mode.setText(batch.display_title if batch else "")
        modern = bool(batch and batch.complete and batch.mode != "offline"
                      and (batch.folder / "Skill版本.csv").is_file()
                      and not (batch.folder / "Skill版本.csv").is_symlink())
        self.replay_button.setVisible(modern)
        names = list(self.data or self.finals)
        for widget, name in zip(
            self.series_names, ("影子 A · 基础学习", "影子 B · 带复查")
            if batch and batch.mode != "offline" else ("逐轮更新", "历史复查")
        ):
            widget.setText(name)
        self.time.setText(batch.created.strftime("%Y-%m-%d  %H:%M") if batch else "")
        self.canvas.setVisible(bool(names))
        self.empty.setVisible(not names)
        self.score_strip.hide()
        for value in self.score_labels.values():
            value.clear()
        self.score_title.clear()
        self.explanation.clear()
        if not names:
            self.empty.setText(
                "未能读取完整的逐轮数据，请在实验记录中核对明细。"
                if batch
                else "运行一次实验后，这里会显示两种方法在各观测点的平均恢复率。"
            )
            return
        for i, tab in enumerate(self.skills.buttons()):
            tab.setVisible(i < len(names))
            if i < len(names):
                tab.setText(names[i])
        self.select(0)

    def select(self, i):
        tab = self.skills.button(i)
        tab.setChecked(True)
        skill = tab.text()
        summary = self.finals.get(skill)
        points = self.data.get(skill, [])
        self.score_strip.setVisible(summary is not None)
        self.score_title.setText("")
        note = "相对恢复率以无技能对照为 0%，目标 Agent 为 100%。横轴为每组向目标提问的次数。"
        if summary:
            suffix = " · 3 次合计" if summary.trials == 3 else ""
            self.score_title.setText("最终答对题数" + suffix)
            for role, value in self.score_labels.items():
                value.setText(f"{summary.hits[role]}/{summary.total}")
            if not summary.eligible:
                note = "目标 Agent 的答对数没有超过无技能对照，相对恢复率不适用。"
            elif not points:
                note = "逐题记录不完整，无法绘制相对恢复率曲线。"
            elif summary.eligible < summary.trials:
                excluded = summary.trials - summary.eligible
                note = (f"有 {excluded} 次目标答对数未超过无技能对照，恢复率不适用。"
                        f"曲线仅统计其余 {summary.eligible} 次。横轴为每组提问次数。")
            elif summary.trials > 1:
                note = "每次以无技能对照为 0%、目标 Agent 为 100%，再取三次恢复率的平均值。横轴为每组提问次数。"
        elif self.batch.mode == "offline":
            note = "这是旧版规则模拟，仅展示模拟恢复率。横轴为每组调用次数。"
        else:
            self.score_title.setText("评分汇总缺失或不一致")
        self.explanation.setText(note)
        self.chart.setVisible(bool(points) and (not summary or summary.eligible > 0))
        self.curve.set_points(points)

    def legend(self, data):
        if data:
            text = f"提问 {data[0]} 次后" if data[0] else "学习前"
            self.point.setText(text if self.batch.mode == "pilot" else text + " · 均值")
            for value, item in zip(self.values, data[1:]):
                value.setText(pct(item))
        else:
            self.point.clear()
            for value in self.values:
                value.clear()
