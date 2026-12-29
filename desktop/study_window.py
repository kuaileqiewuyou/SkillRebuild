"""Desktop workspace for self-owned text skills."""

import threading
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QWidget,
)

from skillrebuild import study_archive, study_run
from skillrebuild.paths import ROOT
from skillrebuild.study import MAIN, REF, ROLES, STAGES, Stopped, schedule
from skillrebuild.study_verify import verify

from .art import logo
from .ocean_ui import clear, text
from .study_results import StudyResults, usage_text
from .study_setup import Profiles, Setup, combo
from .theme import button, divider, label, row, scroll, vbox

STYLE = """
QWidget#studyRoot,QWidget#studyCenter,QWidget#paper, QScrollArea#studyForm > QWidget > QWidget {background:white;}
QFrame#studyRail,QWidget#historyContent, QScrollArea#studyHistory > QWidget > QWidget {background:#f5f7fb;}
QFrame#studyRail {border-right:1px solid #e5eaf2;}
QPushButton#historyItem,QPushButton#pref {text-align:left;min-height:42px;border:none;background:transparent;
color:#334766;padding:0 10px;border-radius:8px;font-size:14px;}
QPushButton#historyItem:hover,QPushButton#pref:hover{background:#e9eef8;}
QPushButton#historyItem:checked{background:#e3ecff;color:#174fd6;font-weight:600;}
QPushButton#historyItem:disabled,QPushButton#pref:disabled{color:#93a2b6;}
QPushButton#newStudy {text-align:left;min-height:41px;background:#fff;color:#1a3f80;
font-weight:600;padding:0 13px;border:1px solid #d6deed;border-radius:9px;}
QPushButton#newStudy:hover{background:#f1f6ff;border-color:#a1bfff;}
QPushButton#newStudy:disabled {color:#95a2bc;}
QPlainTextEdit {background:#f8fafd;border:1px solid #e2e8f2;border-radius:8px;padding:9px;
selection-background-color:#285dec;selection-color:white;font:13px 'Microsoft YaHei UI';}
QListWidget {border:1px solid #e4eaf3;background:white;border-radius:9px;padding:5px;outline:none;}
QListWidget::item {padding:9px 8px;border-radius:6px;font-size:13px;color:#31445e;}
QListWidget::item:selected {background:#eaf1ff;color:#154fcb;}
QListWidget::item:hover:!selected{background:#f3f6fb;}
QSplitter::handle{background:#e4e9f2;}
QFrame#pane {background:white;}
QPushButton#stage {background:white;color:#667793;border:0;padding:0 5px;font-size:13px;min-height:34px;}
QPushButton#stage:checked {background:#eaf1ff;color:#194fc2;font-weight:600;}
QPushButton#stage:hover {background:#eff4fb;}
QPushButton#stage:disabled {color:#9ba8bd;}
QPushButton#stop {background:white;color:#b24433;border:1px solid #efc6be;}
"""


def model_label(models):
    if len(set(models.values())) > 1:
        return "混合模型"
    name = models["builder"]
    return {"deepseek-flash": "DeepSeek Flash", "Qwen2.5-1.5B-Instruct": "Qwen2.5 1.5B"}.get(name, name[:18])


class Runner(QThread):
    update = Signal(object)

    def __init__(self, root, options, parent):
        super().__init__(parent)
        self.root, self.options = root, options
        self.cancelled = threading.Event()
        self.running = threading.Event()
        self.running.set()
        self.batch = None

    def checkpoint(self):
        if not self.running.is_set():
            self.update.emit({"paused": True})
        self.running.wait()
        if self.cancelled.is_set():
            raise Stopped()

    def stop(self):
        self.cancelled.set()
        self.running.set()

    def run(self):
        try:
            self.batch = study_run.run(
                self.root, **self.options, emit=self.update.emit, checkpoint=self.checkpoint
            )
        except Exception:  # noqa: BLE001
            # Exceptions from a transport or a model can include user data.
            self.batch = None
        finally:
            self.options.clear()


class Files(QFrame):
    def __init__(self):
        super().__init__(objectName="pane")
        self.setMinimumWidth(218)
        lay = vbox(self, 0, 10)
        lay.setContentsMargins(16, 0, 0, 0)
        lay.addWidget(label("生成文件", "section"))
        self.version = combo()
        self.version.setAccessibleName("文件版本")
        self.version.currentIndexChanged.connect(self.render)
        lay.addWidget(self.version)
        self.pick = combo()
        self.pick.setAccessibleName("选择文件")
        self.pick.addItems([MAIN, REF])
        self.pick.currentIndexChanged.connect(self.render)
        lay.addWidget(self.pick)
        self.editor = QPlainTextEdit()
        self.editor.setAccessibleName("文件预览")
        self.editor.setReadOnly(True)
        lay.addWidget(self.editor, 1)
        self.status = label("", "small", True)
        lay.addWidget(self.status)

    def reset(self):
        self.version.clear()
        self.pick.clear()
        self.pick.addItems([MAIN, REF])
        self.pick.setCurrentIndex(0)
        self.render()

    def add(self, e):
        if e.get("files"):
            for filename in e["files"]:
                if self.pick.findText(filename) < 0:
                    self.pick.addItem(filename)
            name = f"第 {e['trial']} 次 · {e['title']}"
            compact = name.replace("references/规则.md", "规则表").replace("SKILL.md", "说明")
            self.version.addItem(compact.split(" · 同分")[0], e["files"])
            self.version.setItemData(self.version.count() - 1, name, Qt.ToolTipRole)
            self.version.setCurrentIndex(self.version.count() - 1)
            return self.version.count() - 1
        return -1

    def render(self):
        data = self.version.currentData() or {}
        content = data.get(self.pick.currentText(), "")
        self.editor.setPlainText(content)
        self.editor.setPlaceholderText("生成方案后，此处会显示文件正文。")
        self.status.setText(f"{len(content)} 字符  ·  只读快照" if content else "等待生成")


class Timeline(QWidget):
    def __init__(self, files):
        super().__init__()
        self.files = files
        box = vbox(self, 0, 10)
        lane = row(4)
        self.stages = []
        for i, name in enumerate(STAGES):
            b = button(name, lambda _, k=i: self.jump(k), "stage")
            b.setCheckable(True)
            lane.addWidget(b, 1)
            self.stages.append(b)
        box.addLayout(lane)
        self.steps = QListWidget()
        self.steps.setAccessibleName("实验记录明细")
        self.steps.currentRowChanged.connect(self.show_event)
        self.steps.setMinimumHeight(112)
        self.detail = QPlainTextEdit()
        self.detail.setAccessibleName("选中步骤的原始记录")
        self.detail.setReadOnly(True)
        self.detail.setMinimumHeight(85)
        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(self.steps)
        splitter.addWidget(self.detail)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([310, 220])
        splitter.setHandleWidth(6)
        box.addWidget(splitter, 1)
        self.reset()

    def reset(self):
        self.entries = []
        self.steps.clear()
        self.detail.clear()
        self.detail.setPlaceholderText("已选定任务，等待模型返回…")
        self.files.reset()
        for btn in self.stages:
            btn.setEnabled(False)
            btn.setChecked(False)

    def add(self, e, follow=True):
        if "stage" not in e:
            return
        number = e["stage"]
        self.stages[number].setEnabled(True)
        self.entries.append((e, self.files.add(e)))
        title = f"第 {e['trial']} 次    /    {STAGES[number]}      {e['title']}"
        self.steps.addItem(title)
        self.steps.item(len(self.entries) - 1).setToolTip(title)
        if follow:
            self.steps.setCurrentRow(len(self.entries) - 1)
            self.steps.scrollToBottom()

    def jump(self, number):
        idx = next((i for i, (e, _) in reversed(list(enumerate(self.entries))) if e["stage"] == number), None)
        if idx is not None:
            self.steps.setCurrentRow(idx)

    def show_event(self, index):
        if not 0 <= index < len(self.entries):
            return
        e, version = self.entries[index]
        for i, btn in enumerate(self.stages):
            btn.setChecked(i == e["stage"])
        self.detail.setPlainText(
            f"第 {e['trial']} 次  ·  目标已调用 {e['calls']} 次  ·  累计请求 {e['requests']} 次\n\n" + e["detail"]
        )
        if version >= 0:
            self.files.version.setCurrentIndex(version)


class StudyWindow(QMainWindow):
    def __init__(self, root=ROOT):
        super().__init__()
        self.root = Path(root)
        self.setWindowTitle("SkillRebuild  ·  Daydreaming 技能实验")
        self.setWindowIcon(QIcon(logo(64)))
        self.setMinimumSize(930, 605)
        area = self.screen().availableGeometry()
        self.resize(min(1290, area.width() - 40), min(844, area.height() - 54))
        self.setStyleSheet(STYLE)
        self.batch = None
        self.worker = None
        self.old = None
        self.closing = False
        frame = QWidget(objectName="studyRoot")
        self.setCentralWidget(frame)
        whole = row(0)
        whole.setContentsMargins(0, 0, 0, 0)
        frame.setLayout(whole)
        whole.addWidget(self.make_rail())
        body = vbox(None, 0, 0)
        whole.addLayout(body, 1)
        head = row(9)
        head.setContentsMargins(24, 11, 22, 11)
        self.crumb = text("Daydreaming", 15, "#536784", 600)
        self.crumb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        head.addWidget(self.crumb, 1)
        self.info = button("实验方法", self.method, "link")
        self.review = button("复算成绩", self.verify_current)
        self.folder = button("  报告与文件", self.open_folder, "", "folder")
        self.show_files = button("  文件", None, "", "doc")
        self.show_files.setCheckable(True)
        for b in (self.info, self.review, self.folder, self.show_files):
            head.addWidget(b)
        body.addLayout(head)
        body.addWidget(divider())
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        form = QWidget(objectName="paper")
        band = row(0)
        band.setContentsMargins(33, 25, 33, 20)
        form.setLayout(band)
        self.setup = Setup(self.root)
        band.addStretch()
        band.addWidget(self.setup, 1000)
        band.addStretch()
        self.setup.model_settings.connect(self.settings)
        self.setup.start.connect(self.launch)
        self.form = scroll(form)
        self.form.setObjectName("studyForm")
        self.stack.addWidget(self.form)
        self.workspace = self.make_workspace()
        self.stack.addWidget(self.workspace)
        self.fresh()

    def make_rail(self):
        rail = QFrame(objectName="studyRail")
        rail.setFixedWidth(220)
        box = vbox(rail, 13, 8)
        logo_bar = row(9)
        logo_bar.setContentsMargins(6, 9, 0, 16)
        mark = label()
        mark.setPixmap(logo(30))
        logo_bar.addWidget(mark)
        logo_bar.addWidget(label("SkillRebuild", "wordmark"))
        logo_bar.addStretch()
        box.addLayout(logo_bar)
        self.new = button("   新建实验", self.fresh, "newStudy", "plus")
        box.addWidget(self.new)
        box.addSpacing(11)
        title = row()
        title.addWidget(label("  实验记录", "muted"))
        title.addStretch()
        self.history_refresh = button("刷新", self.refresh, "link")
        title.addWidget(self.history_refresh)
        box.addLayout(title)
        self.history = QWidget(objectName="historyContent")
        self.items = vbox(self.history, 0, 3)
        panel = scroll(self.history)
        panel.setObjectName("studyHistory")
        panel.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box.addWidget(panel, 1)
        self.older = button("  旧版实验", self.legacy, "pref", "history")
        self.settings_button = button("  模型设置", self.settings, "pref", "settings")
        box.addWidget(self.older)
        box.addWidget(self.settings_button)
        return rail

    def make_workspace(self):
        frame = QWidget(objectName="studyCenter")
        body = vbox(frame, 19, 13)
        self.top = row()
        self.title = text("", 20, "#142440", 650, True)
        self.top.addWidget(self.title, 1)
        self.pause = button("暂停", self.pause_requested)
        self.stop = button("停止", self.stop_requested, "stop")
        self.top.addWidget(self.pause)
        self.top.addWidget(self.stop)
        body.addLayout(self.top)
        self.description = label("", "muted", True)
        body.addWidget(self.description)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        body.addWidget(self.progress)
        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        center = QWidget()
        col = vbox(center, 0, 12)
        col.setContentsMargins(0, 0, 13, 0)
        tabs = row(5)
        self.flow = button("实验过程", lambda: self.tab(0), "tab")
        self.result = button("评测结果", lambda: self.tab(1), "tab")
        for b in (self.flow, self.result):
            b.setCheckable(True)
            tabs.addWidget(b)
        tabs.addStretch()
        self.parameters = button("实验参数", self.show_parameters, "link")
        tabs.addWidget(self.parameters)
        col.addLayout(tabs)
        self.middle = QStackedWidget()
        self.files = Files()
        self.timeline = Timeline(self.files)
        self.middle.addWidget(self.timeline)
        self.results = StudyResults()
        self.results.trial.currentIndexChanged.connect(self.select_sealed)
        self.result_scroll = scroll(self.results)
        self.middle.addWidget(self.result_scroll)
        col.addWidget(self.middle, 1)
        self.split.addWidget(center)
        self.split.addWidget(self.files)
        self.split.setSizes([674, 311])
        self.split.setHandleWidth(1)
        body.addWidget(self.split, 1)
        self.show_files.toggled.connect(self.files.setVisible)
        return frame

    def refresh(self):
        clear(self.items)
        try:
            self.records = study_archive.list_batches(self.root)
        except OSError:
            self.records = []
        self.history_buttons = []
        for meta in self.records:
            date = meta["started"][5:16]
            name = meta["title"]
            if len(name) > 6:
                name = name[:5] + "…"
            status = {"completed": "", "failed": "! ", "stopped": "– "}[meta["status"]]
            model = model_label(meta["models"])
            b = button(
                f"{status}{name}   {date}\n{model}", lambda _, k=meta["id"]: self.restore(k), "historyItem"
            )
            b.setStyleSheet("font-size:13px;padding:4px 6px;min-height:43px;")
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setCheckable(True)
            b.setChecked(bool(self.batch and self.batch["id"] == meta["id"]))
            b.setToolTip(
                meta["title"]
                + "  ·  "
                + meta["started"]
                + "  ·  "
                + {"completed": "已完成", "failed": "未完成", "stopped": "已停止"}[meta["status"]]
            )
            self.items.addWidget(b)
            self.history_buttons.append(b)
        if not self.records:
            self.items.addWidget(label("  还没有实验记录", "muted"))
        self.items.addStretch()

    def fresh(self):
        if self.worker:
            return
        self.batch = None
        self.stack.setCurrentIndex(0)
        self.crumb.setText("Daydreaming")
        self.setup.refresh()
        self.setup.more.setChecked(False)
        self.form.verticalScrollBar().setValue(0)
        self.actions(False)
        self.refresh()

    def actions(self, active):
        saved = bool(self.batch and not self.batch.get("save_error"))
        for b in (self.new, self.history_refresh, self.history, self.settings_button, self.older):
            b.setEnabled(not active)
        for b in (self.pause, self.stop, self.progress):
            b.setVisible(active)
        self.info.setVisible(not self.batch and not active)
        self.parameters.setVisible(bool(self.batch))
        self.folder.setVisible(saved)
        self.review.setVisible(saved and self.batch["status"] == "completed")
        self.show_files.setVisible(active or bool(self.batch))
        self.result.setEnabled(bool(self.batch and self.batch["status"] == "completed"))

    def tab(self, idx):
        self.flow.setChecked(idx == 0)
        self.result.setChecked(idx == 1)
        self.middle.setCurrentIndex(idx)
        if idx:
            self.result_scroll.verticalScrollBar().setValue(0)
            self.select_sealed(self.results.trial.currentIndex())
        else:
            self.timeline.show_event(self.timeline.steps.currentRow())

    def select_sealed(self, index):
        for event, version in self.timeline.entries:
            if event["stage"] == 3 and event["trial"] == index + 1 and version >= 0:
                self.files.version.setCurrentIndex(version)
                return

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.width() < 1110 and hasattr(self, "show_files"):
            self.show_files.setChecked(False)

    def enter(self, title):
        self.stack.setCurrentIndex(1)
        self.crumb.setText("Daydreaming  /  " + title[:22])
        self.timeline.reset()
        self.results.load(None)
        self.show_files.setChecked(self.width() >= 1110)
        self.files.setVisible(self.show_files.isChecked())
        self.tab(0)

    def launch(self, options):
        if self.worker:
            return
        self.batch = None
        task = options["task"]
        self.enter(task.title)
        self.total = sum(
            schedule(
                options["budget"], options["repeats"], task.test_count, task.key, options.get("eval_repeats", 1)
            ).values()
        )
        self.progress.setRange(0, self.total)
        self.progress.setValue(0)
        self.pause.setText("暂停")
        self.pause.setEnabled(True)
        self.stop.setEnabled(True)
        self.actions(True)
        self.title.setText("准备运行")
        self.description.setText("正在校验任务与模型资源…")
        self.worker = Runner(self.root, options, self)
        self.worker.update.connect(self.receive)
        self.worker.finished.connect(self.done)
        self.worker.start()

    def receive(self, e):
        if not self.worker:
            return
        if e.get("paused"):
            if not self.worker.running.is_set():
                self.title.setText("已暂停")
            return
        n = e["requests"]
        self.progress.setValue(n)
        if self.worker.running.is_set() and not self.worker.cancelled.is_set():
            self.title.setText(e["title"] if e.get("progress") else STAGES[e["stage"]])
        self.description.setText(
            f"第 {e['trial']} 次实验     ·     本次目标调用 {e['calls']} 次     ·     总请求 {n} / {self.total}"
        )
        self.timeline.add(e)

    def pause_requested(self):
        if not self.worker:
            return
        if self.worker.running.is_set():
            self.worker.running.clear()
            self.title.setText("当前请求结束后暂停")
            self.pause.setText("继续")
        else:
            self.worker.running.set()
            self.pause.setText("暂停")
            self.title.setText("继续运行")

    def stop_requested(self):
        if self.worker:
            self.worker.stop()
            self.title.setText("正在停止，等待当前请求结束")
            self.stop.setEnabled(False)
            self.pause.setEnabled(False)

    def done(self):
        batch = self.worker.batch
        self.worker.deleteLater()
        self.worker = None
        if batch is None:
            self.fresh()
            QMessageBox.warning(self, "实验未完成", "模型服务或任务处理失败。请检查配置与任务目录。")
        else:
            self.load(batch)
        if self.closing:
            QTimer.singleShot(0, self.close)

    def load(self, batch):
        self.batch = batch
        self.enter(batch["title"])
        self.actions(False)
        for event in batch["events"]:
            self.timeline.add(event, False)
        if self.timeline.entries:
            self.timeline.steps.setCurrentRow(len(self.timeline.entries) - 1)
        status = {"completed": "已完成", "failed": "未完成", "stopped": "已停止"}[batch["status"]]
        if batch.get("method_version") == "2.0":
            status = "诊断批次，操作格式有歧义"
        self.title.setText(f"{batch['title']}  ·  {status}")
        self.description.setText(
            batch.get("save_error")
            or batch.get("error")
            or f"{model_label(batch['models'])}    ·    {batch['started']}    ·    每次目标调用 {batch['budget']} 次    ·    独立实验 {batch['repeats']} 次"
        )
        if batch["status"] == "completed":
            self.results.load(batch)
            self.tab(1)
        self.refresh()

    def restore(self, ref):
        if self.worker:
            return
        try:
            self.load(study_archive.load(self.root, ref))
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
            self.fresh()
            QMessageBox.warning(self, "无法读取", "实验记录已变动或文件不完整。")

    def open_folder(self):
        path = self.root / "技能实验" / self.batch["id"]
        if not path.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(self, "打开失败", str(path))

    def verify_current(self):
        folder = None
        if self.batch.get("custom_source") or self.batch["task"] == "custom":
            path = QFileDialog.getExistingDirectory(self, "选择实验使用的原始 Skill 文件夹")
            if not path:
                return
            folder = Path(path)
        try:
            status = verify(self.root, self.batch["id"], folder)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "未通过", str(exc))
        else:
            QMessageBox.information(
                self, "离线复算", status + "\n复算只检查记录和分数是否一致，模型表现请看留出评测。"
            )

    def show_parameters(self):
        b = self.batch
        body = "\n".join(f"{label}    {b['models'][r]}" for r, label in ROLES.items())
        if b["task"] == "fulfillment":
            a = b["allocation"]
            body += f"\n\n独立留出题 {b['test_count']} 道，每组每次重建每题评测 {b['eval_repeats']} 次。\n目标调用分配 {a['infer']} / {a['select']} / {sum(a['refine'])}，{a['plans']} 套方案，每文件 {a['versions']} 个版本。\n目标与评测温度 0.2，重建温度 0.7，top-p 0.95。"
        QMessageBox.information(
            self,
            "实验参数",
            f"{b['title']}    ·    Output\n{body}\n\n目标调用预算 {b['budget']} 次 / 试次    ·    重复 {b['repeats']} 次\n起始种子 {b['seed']}\n{usage_text(b)}\n\n任务指纹  {b['fingerprint'][:16]}\n批次编号  {b['id']}",
        )

    def method(self):
        if self.setup.task and self.setup.task.key == "fulfillment":
            QMessageBox.information(
                self,
                "仓配履约实验",
                "从三份自建技能文件生成目标答卷。重建模型只观察公开开发题及最终答卷。完整实验分别用 64、12、20 次目标调用归纳属性、比较六套方案和逐文件验证。\n\n"
                "所有重建版本都封存后，再用相同的评测模型在无技能、重建、原始三组分别执行。操作单写入模拟库存，执行回执用于生成最终交付单。\n\n"
                "每个任务的 SR 按最终交付全对的比例计算，U 按实际通过的中间检查数除以检查总数计算。五类任务等权平均后，以无技能为起点、原始组为参照算恢复率。每题重复不会增加独立题数。\n\n采用自建仓配题和本地执行器，未复测论文原始任务。",
            )
            return
        QMessageBox.information(
            self,
            "实验方法",
            "实验分五步进行。先从开发答卷归纳属性，比较两个方案，再分别复核规则文件与说明文件。所有试次都封存后，才使用留出题评测。\n\n目标预算只计算开发期目标模型请求。三组和两个中间版本均由评测模型作答。程序按预定义字段评分，完全正确率为 SR，字段通过率为本项目的 U。\n\n相对恢复率 =（重建 − 无技能）÷（原始 − 无技能）。原始组无提升时不计算。\n\n这里使用自建文本任务，属于方法验证。",
        )

    def settings(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("模型设置")
        dialog.resize(755, 540)
        box = vbox(dialog, 16, 10)
        editor = Profiles()
        box.addWidget(editor)
        editor.saved.connect(dialog.accept)
        if dialog.exec() == QDialog.Accepted:
            self.setup.refresh()
        dialog.deleteLater()

    def legacy(self):
        from .ocean_window import ResearchWindow

        if self.old is None:
            self.old = ResearchWindow(self.root)
        self.old.showNormal()
        self.old.raise_()
        self.old.activateWindow()

    def closeEvent(self, event):
        if self.worker:
            event.ignore()
            if (
                not self.closing
                and QMessageBox.question(
                    self,
                    "实验进行中",
                    "停止后将保存当前进度并退出。确定停止吗？",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                == QMessageBox.Yes
            ):
                self.closing = True
                if self.worker:
                    self.stop_requested()
                else:
                    QTimer.singleShot(0, self.close)
            return
        if self.old and self.old.isVisible() and not self.old.close():
            event.ignore()
            return
        event.accept()
