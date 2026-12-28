"""Native history browser, read-only CSV viewer and export actions."""

import csv
from html import escape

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
    QPlainTextEdit,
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
            text = self.view[index.row()][index.column()]
            # Tooltips may otherwise interpret model-provided text as HTML.
            return text if role == Qt.DisplayRole else "<pre>" + escape(text) + "</pre>"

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
            info += (
                "角色 original、plain、basic、review 分别为目标 Agent、无技能对照、基线影子和 RSI 影子。"
            )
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


class SkillVersions(QDialog):
    """只显示模型在本批次写下的文字，不解析 Markdown，不访问外部资源。"""

    def __init__(self, parent, batch):
        super().__init__(parent)
        self.setWindowTitle(f"Skill 版本  ·  {batch.title}  ·  {batch.created:%Y-%m-%d %H:%M:%S}")
        self.resize(min(1040, parent.window().width()), min(715, parent.window().height()))
        body = vbox(self, 22, 12)
        path = batch.folder / "Skill版本.csv"
        if not path.is_file() or path.is_symlink():
            raise ValueError("未找到此批次的版本记录。")
        self.runs = {}
        required = {
            "技能",
            "重复序号",
            "方法",
            "目标调用",
            "差异说明",
            "候选Skill",
            "决策",
            "保留Skill",
            "失败类型",
        }
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            if not required.issubset(reader.fieldnames or ()):
                raise ValueError("版本记录缺少必要字段。")
            for record in reader:
                if None in record or None in record.values():
                    raise ValueError("版本记录的字段数量异常。")
                key = (record["技能"], record["重复序号"], record["方法"])
                self.runs.setdefault(key, []).append(record)
        if not self.runs:
            raise ValueError("此批次尚无可用的版本记录。")

        header = row(10)
        header.addWidget(label("影子 Agent", "section"))
        self.run = QComboBox()
        self.run.setAccessibleName("技能、题序与方法")
        skills = {"tide": "潮位分区", "flag": "旗语译码", "buoy": "浮标统计"}
        methods = {"basic": "基线", "review": "RSI", "逐轮更新": "基线", "历史复查": "RSI"}
        for skill, trial, method in self.runs:
            text = f"{skills.get(skill, skill)}   /   第 {trial} 次题序   /   {methods.get(method, method)}"
            self.run.addItem(text)
        header.addWidget(self.run, 1)
        self.previous = button("上一轮", lambda: self.round.setCurrentIndex(self.round.currentIndex() - 1))
        self.next = button("下一轮", lambda: self.round.setCurrentIndex(self.round.currentIndex() + 1))
        self.round = QComboBox()
        self.round.setAccessibleName("目标调用次数")
        self.round.setMinimumWidth(130)
        header.addWidget(self.previous)
        header.addWidget(self.round)
        header.addWidget(self.next)
        body.addLayout(header)
        status = row()
        status.addWidget(label("差异说明", "section"))
        self.decision = label("", "tag")
        status.addWidget(self.decision)
        status.addStretch()
        status.addWidget(label("只读预览  ·  纯文本", "muted"))
        body.addLayout(status)
        self.analysis = self.text_view("差异说明与失败类型")
        self.analysis.setMaximumHeight(126)
        body.addWidget(self.analysis, 1)
        versions = row(14)
        self.candidate = self.text_view("候选 Skill")
        self.kept = self.text_view("本轮保留的 Skill")
        for title, view in (("模型生成的候选 Skill", self.candidate), ("本轮保留的 Skill", self.kept)):
            pane = QWidget()
            col = vbox(pane, 0, 9)
            col.addWidget(label(title, "section"))
            col.addWidget(view)
            versions.addWidget(pane, 1)
        body.addLayout(versions, 3)
        self.run.currentIndexChanged.connect(self.switch_run)
        self.round.currentIndexChanged.connect(self.show_round)
        self.switch_run(0)

    @staticmethod
    def text_view(title):
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setAccessibleName(title)
        view.setStyleSheet(
            "QPlainTextEdit { background:#f8faff; padding:10px; border-radius:8px; border:1px solid #e0e6f0; }"
        )
        return view

    def switch_run(self, index):
        self.entries = list(self.runs.values())[index]
        self.round.blockSignals(True)
        self.round.clear()
        for entry in self.entries:
            self.round.addItem(f"第 {entry['目标调用']} 次调用")
        self.round.setCurrentIndex(len(self.entries) - 1)
        self.round.blockSignals(False)
        self.show_round(self.round.currentIndex())

    def show_round(self, index):
        self.previous.setEnabled(index > 0)
        self.next.setEnabled(index < len(self.entries) - 1)
        current = self.entries[index]
        self.decision.setText(current["决策"] or "未记录决策")
        note = current["差异说明"] or "本轮未生成有效差异说明。"
        if current.get("决策依据"):
            note += "\n决策依据  " + current["决策依据"]
        if current["失败类型"] and current["失败类型"] != current.get("决策依据"):
            note += "\n失败类型  " + current["失败类型"]
        self.analysis.setPlainText(note)
        self.candidate.setPlainText(current["候选Skill"] or "本轮未生成有效候选。")
        self.kept.setPlainText(current["保留Skill"] or "本轮结束后 Skill 仍为空。")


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
        caption_row = row()
        caption_row.addWidget(self.caption)
        caption_row.addStretch()
        self.skill_button = button("Skill 版本", self.show_skills, "primary")
        caption_row.addWidget(self.skill_button)
        box.addLayout(caption_row)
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
        version_file = b.folder / "Skill版本.csv"
        with_skills = b.mode != "offline" and version_file.is_file() and not version_file.is_symlink()
        self.skill_button.setVisible(with_skills)
        methods = "蓝色为基线影子，绿色为 RSI 影子。" if with_skills else "蓝色为逐轮更新，绿色为历史复查。"
        self.summary.setText(
            "按题序取有效均值，" + methods
            if b.complete
            else "继续时将核对模型配置与参数，并复用已保存的有效响应。"
        )
        metrics = history.summarize(b)
        if b.complete and not metrics:
            self.summary.setText("缺少完整的汇总数据，请核对该批次文件夹。")
        for i, val in enumerate(self.values):
            val.setVisible(i < len(metrics))
            if i < len(metrics):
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

    def show_skills(self):
        try:
            dialog = SkillVersions(self, self.batch)
        except (OSError, ValueError, csv.Error) as exc:
            QMessageBox.warning(self, "无法打开 Skill 版本", f"请检查本批次的 Skill版本.csv。{exc}")
            return
        dialog.exec()
        dialog.deleteLater()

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
