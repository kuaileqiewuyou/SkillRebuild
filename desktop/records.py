"""Native history browser, read-only CSV viewer and export actions."""

import csv

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHeaderView,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from .art import BLUE, TEAL
from .theme import label, row, card, vbox, button
from .plot import pct
from . import history


def open_path(parent, path):
    if not path or not path.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
        QMessageBox.warning(parent, "未能打开", "请检查文件位置和系统默认打开方式。")


class CsvData(QAbstractTableModel):
    def __init__(self, path):
        super().__init__()
        self.data_rows = []
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            self.headers = next(reader, [])
            for cells in reader:
                if len(cells) == len(self.headers):
                    self.data_rows.append(cells)
        self.view = self.data_rows

    def filter(self, query):
        self.beginResetModel()
        term = query.casefold().strip()
        self.view = (
            [r for r in self.data_rows if term in " ".join(r).casefold()] if term else self.data_rows
        )
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return len(self.view)

    def columnCount(self, parent=QModelIndex()):
        return len(self.headers)

    def data(self, index, role):
        if index.isValid() and role in (Qt.DisplayRole, Qt.ToolTipRole):
            return self.view[index.row()][index.column()]

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole:
            return self.headers[section] if orientation == Qt.Horizontal else str(section + 1)


class Details(QDialog):
    def __init__(self, parent, batch):
        super().__init__(parent)
        self.setWindowTitle(f"{batch.title}  ·  {batch.created:%Y-%m-%d %H:%M:%S}")
        self.resize(min(1140, parent.window().width()), min(720, parent.window().height()))
        box = vbox(self, 22, 16)
        head = row()
        self.files = QComboBox()
        self.files.setMinimumWidth(160)
        names = (
            ("汇总", "逐轮记录", "留出题明细")
            if batch.mode == "offline"
            else ("评分汇总", "开发记录", "逐题结果", "功能项", "模型用量")
        )
        for stem in names:
            path = batch.folder / (stem + ".csv")
            if path.is_file() and not path.is_symlink():
                self.files.addItem(stem, path)
        head.addWidget(self.files)
        self.query = QLineEdit()
        self.query.setPlaceholderText("搜索当前表中的内容")
        self.query.setClearButtonEnabled(True)
        head.addWidget(self.query, 1)
        self.count = label("", "muted")
        head.addWidget(self.count)
        head.addWidget(button("打开文件夹", lambda: open_path(self, batch.folder), symbol="folder"))
        box.addLayout(head)
        self.grid = QTableView()
        self.grid.setAlternatingRowColors(True)
        self.grid.setWordWrap(False)
        self.grid.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.grid.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
        box.addWidget(self.grid, 1)
        info = "原始 CSV 只读预览。悬停可查看完整内容。"
        if batch.mode != "offline":
            info += "模型角色 original、plain、basic、review 分别为原始技能、无技能、逐轮更新、历史复查。"
        box.addWidget(label(info, "muted", True))
        self.files.currentIndexChanged.connect(self.read)
        self.query.textChanged.connect(self.filter)
        self.read()

    def read(self):
        self.query.clear()
        self.table = None
        self.grid.setModel(None)
        try:
            if self.files.currentData() is None:
                raise ValueError
            self.table = CsvData(self.files.currentData())
            self.grid.setModel(self.table)
            self.grid.resizeColumnsToContents()
            for i in range(self.table.columnCount()):
                self.grid.setColumnWidth(i, min(330, max(82, self.grid.columnWidth(i) + 16)))
            self.filter()
        except (ValueError, OSError, csv.Error):
            self.count.setText("无法读取所选 CSV")

    def filter(self):
        if self.table is not None:
            self.table.filter(self.query.text())
            self.count.setText(f"{self.table.rowCount():,} 行")


class Records(QWidget):
    resume = Signal(object)
    refreshed = Signal()
    selected = Signal(object)

    def __init__(self):
        super().__init__(objectName="surface")
        self.batches = []
        self.batch = None
        body = vbox(self, 0, 16)
        top, area = card(20, 13)
        body.addWidget(top, 1)
        head = row()
        head.addWidget(label("本地批次", "section"))
        self.count = label("", "muted")
        head.addWidget(self.count)
        head.addStretch()
        self.filter = QComboBox()
        self.filter.addItems(["全部类型", "规则模拟", "模型试跑", "完整实验", "未完成"])
        self.filter.setMinimumWidth(130)
        self.filter.currentIndexChanged.connect(lambda: self.fill())
        head.addWidget(self.filter)
        head.addWidget(button(" 刷新", self.refreshed.emit, symbol="refresh"))
        area.addLayout(head)
        self.table = QTableWidget(0, 6)
        self.table.setMinimumHeight(130)
        self.table.setHorizontalHeaderLabels(
            ["实验时间", "实验类型", "种子", "每组预算", "调用记录", "状态"]
        )
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setFocusPolicy(Qt.StrongFocus)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 196)
        self.table.itemSelectionChanged.connect(self.display)
        self.table.cellDoubleClicked.connect(self.details)
        area.addWidget(self.table, 1)
        self.panel, box = card(20, 14)
        body.addWidget(self.panel)
        self.caption = label("", "section")
        box.addWidget(self.caption)
        self.summary = label("", "muted", True)
        box.addWidget(self.summary)
        self.values = []
        values = row(15)
        for col in range(3):
            val = label("", wrap=True)
            val.setTextFormat(Qt.RichText)
            self.values.append(val)
            values.addWidget(val, 1)
        box.addLayout(values)
        actions = row(9)
        self.folder = button(" 文件夹", lambda: open_path(self, self.batch.folder), symbol="folder")
        self.exporter = button(" 导出记录表数据", self.export, symbol="download")
        self.report = button(" 打开网页报告", lambda: open_path(self, self.batch.report), symbol="doc")
        self.curve = button(" 查看曲线", lambda: self.selected.emit(self.batch), symbol="chart")
        self.detail = button("查看明细", self.details, "primary")
        self.restart = button("继续此批次", lambda: self.resume.emit(self.batch), "primary")
        actions.addWidget(self.folder)
        actions.addWidget(self.exporter)
        actions.addStretch()
        for btn in (self.report, self.curve, self.detail, self.restart):
            actions.addWidget(btn)
        box.addLayout(actions)

    def load(self, batches, select=None):
        self.batches = batches
        if select:
            self.filter.blockSignals(True)
            self.filter.setCurrentIndex(0)
            self.filter.blockSignals(False)
        self.fill(select)

    def fill(self, select=None):
        kind = self.filter.currentText()
        self.visible_batches = [
            b
            for b in self.batches
            if kind in ("全部类型", b.title) or (kind == "未完成" and not b.complete)
        ]
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self.visible_batches))
        chosen = 0
        for i, batch in enumerate(self.visible_batches):
            if batch.folder == select:
                chosen = i
            amount = (
                "—"
                if batch.calls is None
                else ("本地 " if batch.mode == "offline" else "模型 ") + str(batch.calls) + " 次"
            )
            for j, text in enumerate(
                [
                    batch.created.strftime("%Y-%m-%d   %H:%M:%S"),
                    batch.title,
                    str(batch.seed),
                    f"{batch.limit} 次",
                    amount,
                    "已完成" if batch.complete else "未完成",
                ]
            ):
                cell = QTableWidgetItem(text)
                cell.setTextAlignment(Qt.AlignCenter)
                if j == 5:
                    cell.setForeground(QColor("#09877a" if batch.complete else "#b67112"))
                cell.setToolTip(batch.folder.name)
                self.table.setItem(i, j, cell)
        if self.visible_batches:
            self.table.selectRow(chosen)
        self.table.blockSignals(False)
        self.count.setText(
            f"共 {len(self.visible_batches)} 条" if self.visible_batches else "此分类下暂无实验"
        )
        self.display()

    def display(self):
        rows = self.table.selectionModel().selectedRows()
        self.batch = b = self.visible_batches[rows[0].row()] if rows else None
        self.panel.setVisible(b is not None)
        if not b:
            return
        self.caption.setText("最终相对恢复率" if b.complete else "未完成的实验")
        self.summary.setText(
            "按题序取有效均值，蓝色为逐轮更新，绿色为历史复查。"
            if b.complete
            else "继续时将核对模型配置与参数，并复用已保存的有效响应。"
        )
        metrics = history.summarize(b)
        if b.complete and not metrics:
            self.summary.setText("缺少完整的汇总数据，请核对该批次文件夹。")
        for i, val in enumerate(self.values):
            val.setVisible(i < len(metrics))
            if i < len(metrics):
                from html import escape

                name, a, c = metrics[i]
                val.setText(
                    f'<b>{escape(name)}</b><br><span style="color:{BLUE};font-size:17px">{pct(a)}</span>'
                    f' &nbsp; / &nbsp; <span style="color:{TEAL};font-size:17px">{pct(c)}</span>'
                )
        self.exporter.setVisible(b.complete and b.mode != "offline")
        self.report.setVisible(b.complete and bool(b.report))
        self.detail.setVisible(b.complete)
        self.curve.setVisible(b.complete)
        self.restart.setVisible(not b.complete)

    def details(self, *_):
        if self.batch and self.batch.complete:
            Details(self, self.batch).exec()

    def export(self):
        from tools.export_records import export

        code, ok = QInputDialog.getText(
            self, "导出记录表数据", "输入新的批次编号，例如 M001。将生成 3 份本地 TSV 文件。"
        )
        if ok:
            try:
                code = code.strip()
                export(self.batch.folder, code)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
                QMessageBox.warning(self, "导出未完成", str(exc))
                return
            open_path(self, self.batch.folder / ("表格追加_" + code))
