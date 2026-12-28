"""Plot the paired estimates at recorded checkpoints only."""

import math
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QLinearGradient
from PySide6.QtWidgets import QButtonGroup, QFrame, QVBoxLayout, QWidget

from .art import BLUE, TEAL, MUTED
from .theme import button, divider, label, row, vbox
from . import history


def pct(x):
    return "不适用" if x is None else f"{x:.2%}"


class Curve(QWidget):
    sampled = Signal(object)

    def __init__(self):
        super().__init__()
        self.points = []
        self.active = None
        self.setMouseTracking(True)
        self.setMinimumSize(320, 166)
        self.setAccessibleName("按开发目标调用次数绘制的相对恢复率曲线")

    def set_points(self, points):
        self.points = points
        self.active = None
        self.sampled.emit(points[-1] if points else None)
        self.update()

    def plot_rect(self):
        return QRectF(53, 15, self.width() - 74, self.height() - 47)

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
                    QRectF(0, line_y - 10, 42, 20), Qt.AlignRight | Qt.AlignVCenter, f"{i * step:.0%}"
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

    def __init__(self):
        super().__init__(objectName="card")
        body = vbox(self, 22, 10)
        header = row()
        header.addWidget(label("相对恢复率", "section"))
        self.mode = label("", "tag")
        header.addWidget(self.mode)
        self.time = label("", "small")
        header.addWidget(self.time)
        header.addStretch()
        self.detail = button("查看记录  →", lambda: self.details.emit(self.batch), "link")
        header.addWidget(self.detail)
        body.addLayout(header)
        self.empty = label("运行一次实验后，这里会显示两种方法在各观测点的平均恢复率。", "muted", True)
        self.empty.setAlignment(Qt.AlignCenter)
        body.addWidget(self.empty, 1)
        self.canvas = QWidget()
        layout = vbox(self.canvas, 0, 8)
        tabs = row(6)
        self.skills = QButtonGroup(self)
        for i in range(3):
            tab = button("", kind="tab")
            tab.setCheckable(True)
            self.skills.addButton(tab, i)
            tabs.addWidget(tab)
        self.skills.idClicked.connect(self.select)
        tabs.addStretch()
        tabs.addWidget(label("横轴为每组开发目标调用次数", "small"))
        layout.addLayout(tabs)
        center = row(18)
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
        layout.addLayout(center, 1)
        body.addWidget(self.canvas, 1)

    def load(self, batch):
        self.batch = batch
        self.data = history.curves(batch) if batch else {}
        self.mode.setVisible(batch is not None)
        self.detail.setVisible(batch is not None)
        self.mode.setText(batch.title if batch else "")
        modern = batch and (batch.folder / "Skill版本.csv").is_file()
        for widget, name in zip(
            self.series_names, ("影子 · 基线", "影子 · RSI") if modern else ("逐轮更新", "历史复查")
        ):
            widget.setText(name)
        self.time.setText(batch.created.strftime("%Y-%m-%d  %H:%M") if batch else "")
        self.canvas.setVisible(bool(self.data))
        self.empty.setVisible(not self.data)
        if not self.data:
            self.empty.setText(
                "未能读取完整的逐轮数据，请在实验记录中核对明细。"
                if batch
                else "运行一次实验后，这里会显示两种方法在各观测点的平均恢复率。"
            )
            return
        names = list(self.data)
        for i, tab in enumerate(self.skills.buttons()):
            tab.setVisible(i < len(names))
            if i < len(names):
                tab.setText(names[i])
        self.select(0)

    def select(self, i):
        tab = self.skills.button(i)
        tab.setChecked(True)
        self.curve.set_points(self.data[tab.text()])

    def legend(self, data):
        if data:
            self.point.setText(f"第 {data[0]} 次调用后 · 均值" if data[0] else "初始状态 · 均值")
            for value, item in zip(self.values, data[1:]):
                value.setText(pct(item))
