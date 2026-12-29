"""Native history browser, read-only CSV viewer and export actions."""

import csv
from html import escape

from skillrebuild.agents.notes import SCHEMA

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

from .art import BLUE
from .actors import DECISIONS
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
        self.setWindowTitle(f"{batch.display_title}  ·  {batch.created:%Y-%m-%d %H:%M:%S}")
        self.resize(min(1140, parent.window().width()), min(720, parent.window().height()))
        box = vbox(self, 22, 16)
        head = row()
        self.files = QComboBox()
        self.files.setMinimumWidth(160)
        names = (
            ("汇总", "逐轮记录", "留出题明细")
            if batch.mode == "offline"
            else ("评分汇总", "配对比较", "留出分项", "开发记录", "逐题结果", "功能项", "模型用量")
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
                "original 为目标 Agent，plain 为无技能对照，basic 为影子 A，review 为影子 B。"
                "达标次数取首次测到相对恢复率 ≥ 80% 时的目标调用数。"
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


_ROUND_KEY = ("技能", "重复序号", "方法", "目标调用")
_ANSWERS = ("目标输出", "修改前", "候选", "决策后")
_METHODS = {
    "basic": ("影子 A", "基础学习"),
    "review": ("影子 B", "带复查"),
    "逐轮更新": ("影子 A", "基础学习"),
    "历史复查": ("影子 B", "带复查"),
}


def _round_key(record):
    return tuple(record[name] for name in _ROUND_KEY)


def _answer_rows(folder):
    """开发记录为可选数据。遇到不完整或重复的轮次，不猜测该显示哪次回答。"""
    path = folder / "开发记录.csv"
    output = {}
    try:
        if not path.is_file() or path.is_symlink():
            return {}
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            fields = reader.fieldnames or []
            required = {*_ROUND_KEY, "开发题", *_ANSWERS}
            if len(fields) != len(set(fields)) or not required.issubset(fields):
                return {}
            for record in reader:
                key = _round_key(record)
                valid = all(key) and None not in record and None not in record.values()
                output[key] = record if valid and key not in output else None
    except (OSError, ValueError, csv.Error):
        return {}
    return output


class SkillVersions(QDialog):
    """按本批次的技能、题序、方法和轮次匹配回答。所有模型输出只按纯文本显示。"""

    def __init__(self, parent, batch):
        super().__init__(parent)
        self.setWindowTitle(f"学习回放  ·  {batch.display_title}  ·  {batch.created:%Y-%m-%d %H:%M:%S}")
        self.resize(min(1000, parent.window().width() - 24), min(710, parent.window().height() - 32))
        body = vbox(self, 20, 12)
        path = batch.folder / "Skill版本.csv"
        if not path.is_file() or path.is_symlink():
            raise ValueError("未找到此批次的版本记录。")
        self.runs = {}
        required = {
            *_ROUND_KEY,
            "差异说明",
            "候选Skill",
            "决策",
            "保留Skill",
            "失败类型",
        }
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            fields = reader.fieldnames or []
            if len(set(fields)) != len(fields) or not required.issubset(fields):
                raise ValueError("版本记录缺少必要字段。")
            for record in reader:
                if None in record or None in record.values():
                    raise ValueError("版本记录的字段数量异常。")
                key = _round_key(record)[:3]
                self.runs.setdefault(key, []).append(record)
        if not self.runs:
            raise ValueError("此批次尚无可用的版本记录。")
        self.development = _answer_rows(batch.folder)

        header = row(10)
        self.run = QComboBox()
        self.run.setAccessibleName("技能、题序与方法")
        skills = {"tide": "潮位分区", "flag": "旗语译码", "buoy": "浮标统计"}
        for skill, trial, method in self.runs:
            shadow = " · ".join(_METHODS.get(method, (method,)))
            self.run.addItem(f"{skills.get(skill, skill)}   /   第 {trial} 次   /   {shadow}")
        header.addWidget(self.run, 1)
        self.swap = button("", self.swap_shadow, "link")
        header.addWidget(self.swap)
        self.previous = button("上一轮", lambda: self.round.setCurrentIndex(self.round.currentIndex() - 1))
        self.next = button("下一轮", lambda: self.round.setCurrentIndex(self.round.currentIndex() + 1))
        self.round = QComboBox()
        self.round.setAccessibleName("目标调用次数")
        self.round.setMinimumWidth(130)
        header.addWidget(self.previous)
        header.addWidget(self.round)
        header.addWidget(self.next)
        body.addLayout(header)
        self.question = label("", "section", True)
        body.addWidget(self.question)
        self.answer_grid = QWidget()
        answers = row(10)
        answers.setContentsMargins(0, 0, 0, 0)
        self.answer_grid.setLayout(answers)
        self.answers = {}
        for key in _ANSWERS:
            pane = QWidget()
            column = vbox(pane, 13, 4)
            name = label("", "muted")
            value = label("", "section", True)
            column.addWidget(name)
            column.addWidget(value)
            self.answers[key] = pane, name, value
            answers.addWidget(pane, 1)
        body.addWidget(self.answer_grid)
        status = row()
        status.addWidget(label("本轮决定", "section"))
        self.decision = label("", "tag")
        status.addWidget(self.decision)
        self.reason = label("", "muted", True)
        status.addWidget(self.reason, 1)
        body.addLayout(status)
        self.analysis = self.text_view("影子 Agent 的差异说明与复查记录")
        self.analysis.setMaximumHeight(110)
        body.addWidget(self.analysis, 1)
        versions = row(14)
        self.candidate = self.text_view("候选 Skill")
        self.kept = self.text_view("本轮保留的 Skill")
        for title, view in (("影子 Agent 新写的 Skill", self.candidate), ("本轮实际保留的 Skill", self.kept)):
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
        skill, trial, method = list(self.runs)[index]
        self.entries = self.runs[skill, trial, method]
        self.shadow = _METHODS.get(method, ("影子 Agent",))[0]
        partner = "影子 B" if self.shadow == "影子 A" else "影子 A"
        self.partner = next(
            (i for i, (s, t, m) in enumerate(self.runs)
             if (s, t) == (skill, trial) and _METHODS.get(m, ("",))[0] == partner),
            None,
        )
        self.swap.setVisible(self.partner is not None and method in _METHODS)
        self.swap.setText(f"切换到 {partner}")
        self.round.blockSignals(True)
        self.round.clear()
        for entry in self.entries:
            self.round.addItem(f"第 {entry['目标调用']} 轮")
        self.round.setCurrentIndex(len(self.entries) - 1)
        self.round.blockSignals(False)
        self.show_round(self.round.currentIndex())

    def swap_shadow(self):
        if self.partner is None:
            return
        point = self.entries[self.round.currentIndex()]["目标调用"]
        self.run.setCurrentIndex(self.partner)
        for i, record in enumerate(self.entries):
            if record["目标调用"] == point:
                self.round.setCurrentIndex(i)
                break

    def show_answers(self, current):
        dev = self.development.get(_round_key(current))
        if not dev or not dev["开发题"]:
            self.answer_grid.hide()
            self.question.setText("未找到本轮对应的题目和回答，以下仅显示 Skill 记录。")
            return
        self.answer_grid.show()
        self.question.setText(dev["开发题"])
        shadow_color, tint = ("#0a8877", "#e9f8f5") if self.shadow == "影子 B" else (BLUE, "#eef4ff")
        titles = ("目标 Agent 的回答", self.shadow + " · 修改前", "试用新 Skill", "最终保留的回答")
        for key, title in zip(_ANSWERS, titles):
            pane, name, value = self.answers[key]
            color, bg = ("#7253ce", "#f3f0ff") if key == "目标输出" else (shadow_color, tint)
            pane.setStyleSheet(f"QWidget {{background:{bg};border-radius:9px;}}")
            name.setText(title)
            name.setStyleSheet(f"color:{color};")
            answer = dev[key] or "无有效回答"
            if key == "候选" and (current["决策"] == "保持" or not current["候选Skill"]):
                answer = "未试用"
            value.setText(answer)

    def show_round(self, index):
        self.previous.setEnabled(index > 0)
        self.next.setEnabled(index < len(self.entries) - 1)
        current = self.entries[index]
        self.show_answers(current)
        self.decision.setText(current["决策"] or "未记录决策")
        reason = current.get("决策依据") or ""
        self.reason.setText(DECISIONS.get(reason, reason))
        note = self.shadow + " 的说明    " + (current["差异说明"] or "本轮未生成有效说明。")
        if current.get("候选退化项"):
            note += "\n新版本失分的项目    " + current["候选退化项"]
        if current.get("本轮收到的订正"):
            note += "\n本轮收到的订正    " + current["本轮收到的订正"]
        if current["失败类型"] not in ("", "无", current.get("决策依据")):
            note += "\n保留版本的问题    " + current["失败类型"]
        self.analysis.setPlainText(note)
        self.candidate.setPlainText(current["候选Skill"] or "本轮未生成有效的新 Skill。")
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
        head.addWidget(label("实验列表", "section"))
        self.count = label("", "muted")
        head.addWidget(self.count)
        head.addStretch()
        self.filter = QComboBox()
        self.filter.addItems(["全部类型", "模型试跑", "单项实验", "完整实验", "规则模拟", "未完成"])
        self.filter.setMinimumWidth(130)
        self.filter.currentIndexChanged.connect(lambda: self.fill())
        head.addWidget(self.filter)
        head.addWidget(button(" 刷新", self.refreshed.emit, symbol="refresh"))
        area.addLayout(head)
        self.table = QTableWidget(0, 6)
        self.table.setMinimumHeight(130)
        self.table.setHorizontalHeaderLabels(
            ["实验时间", "实验类型", "题序种子", "每组轮数", "调用次数", "状态"]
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
        self.empty = label("", "muted", True)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setMinimumHeight(150)
        area.addWidget(self.empty, 1)
        self.panel, box = card(20, 14)
        body.addWidget(self.panel)
        self.caption = label("", "section")
        caption_row = row()
        caption_row.addWidget(self.caption)
        caption_row.addStretch()
        self.skill_button = button(" 学习回放", self.show_skills, "primary", "start")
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
        self.exporter = button(" 导出表格", self.export, symbol="download")
        self.report = button(" 网页报告", lambda: open_path(self, self.batch.report), symbol="doc")
        self.curve = button(" 查看曲线", lambda: self.selected.emit(self.batch), symbol="chart")
        self.detail = button("查看明细", self.details)
        self.restart = button("继续实验", lambda: self.resume.emit(self.batch), "primary")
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
                    batch.display_title,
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
        self.count.setText(f"共 {len(self.visible_batches)} 条")
        self.table.setVisible(bool(self.visible_batches))
        self.empty.setVisible(not self.visible_batches)
        self.empty.setText(
            "这个分类下还没有记录。试试切换到“全部类型”。"
            if self.batches else "还没有实验记录。\n\n先试跑一次，就可以在这里回看目标 Agent 的回答和影子 Agent 的修改过程。"
        )
        self.display()

    def display(self):
        rows = self.table.selectionModel().selectedRows()
        self.batch = b = self.visible_batches[rows[0].row()] if rows else None
        self.panel.setVisible(b is not None)
        if not b:
            return
        self.caption.setText("最终相对恢复率" if b.complete else "实验尚未完成")
        version_file = b.folder / "Skill版本.csv"
        with_skills = b.mode != "offline" and version_file.is_file() and not version_file.is_symlink()
        self.skill_button.setVisible(with_skills)
        methods = ("影子 A", "影子 B") if with_skills else ("逐轮更新", "历史复查")
        if b.complete:
            note = "按各次实验的有效恢复率取平均。"
            if with_skills:
                note += "点击“学习回放”，逐轮查看目标的回答和两个影子如何修改 Skill。"
        elif b.protocol == SCHEMA:
            note = "继续时将核对模型配置与参数，并复用已保存的有效响应。"
        else:
            note = "此断点与当前实验协议不兼容，请新建批次。原始文件仍保留在本地。"
        self.summary.setText(note)
        metrics = history.summarize(b)
        if b.complete and not metrics:
            self.summary.setText("缺少完整的汇总数据，请核对该批次文件夹。")
        for i, val in enumerate(self.values):
            val.setVisible(i < len(metrics))
            if i < len(metrics):
                name, a, c = metrics[i]
                val.setText(
                    f'<b>{escape(name)}</b><br><span style="color:{BLUE}">{methods[0]} &nbsp;{pct(a)}</span>'
                    f' &nbsp; <span style="color:#0a8877">{methods[1]} &nbsp;{pct(c)}</span>'
                )
        self.exporter.setVisible(b.complete and b.mode != "offline")
        self.report.setVisible(b.complete and bool(b.report))
        self.detail.setVisible(b.complete)
        self.curve.setVisible(b.complete)
        self.restart.setVisible(not b.complete and b.protocol == SCHEMA)

    def details(self, *_):
        if self.batch and self.batch.complete:
            Details(self, self.batch).exec()

    def show_skills(self):
        if self.batch:
            self.replay_batch(self.batch)

    def replay_batch(self, batch):
        try:
            dialog = SkillVersions(self, batch)
        except (OSError, ValueError, csv.Error) as exc:
            QMessageBox.warning(self, "无法打开学习回放", f"请检查本批次的 Skill版本.csv。{exc}")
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
