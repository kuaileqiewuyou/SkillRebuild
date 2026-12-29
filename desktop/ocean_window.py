"""默认桌面入口。新批次与旧模型课堂分开管理。"""

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QWidget,
)

from skillrebuild import ocean_archive
from skillrebuild.paths import ROOT

from .art import icon, logo
from .ocean_analysis import AnalysisPage
from .ocean_board import Board
from .ocean_guide import GuidePage
from .ocean_pages import ArchivePage, Overview, Setup
from .ocean_ui import EXTRA, text
from .theme import button, label, row, scroll, vbox

PAGES = (
    ("项目总览", "desk"),
    ("方法与题库", "book"),
    ("实验配置", "settings"),
    ("复现工作台", "panel"),
    ("结果分析", "chart"),
    ("实验记录", "history"),
)


class ResearchWindow(QMainWindow):
    def __init__(self, root=ROOT):
        super().__init__()
        self.root = Path(root)
        self.current = None
        self.latest = None
        self.setStyleSheet(EXTRA)
        self.setWindowTitle("SkillRebuild   ·   Daydreaming 研究工作台")
        self.setWindowIcon(QIcon(logo(64)))
        self.setMinimumSize(990, 610)
        space = self.screen().availableGeometry()
        self.resize(min(1260, space.width() - 42), min(836, space.height() - 60))
        base = QWidget(objectName="surface")
        self.setCentralWidget(base)
        whole = QHBoxLayout(base)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        whole.addWidget(self.sidebar())
        body = vbox(None, 0, 17)
        body.setContentsMargins(25, 22, 25, 17)
        whole.addLayout(body, 1)
        top = row(11)
        self.title = label("", "heading")
        top.addWidget(self.title)
        self.batch_name = label("", "muted")
        top.addWidget(self.batch_name)
        top.addStretch()
        self.status = button("查看运行进度", lambda: self.switch(3), "link")
        top.addWidget(self.status)
        self.files = button("  报告与数据", self.open_current, "tiny", "folder")
        self.refresh_button = button("  刷新", self.refresh, "tiny", "refresh")
        self.create = button("  新建实验", lambda: self.configure(""), "primary", "plus")
        for obj in (self.files, self.refresh_button, self.create):
            top.addWidget(obj)
        body.addLayout(top)
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        self.home, self.guide, self.setup = Overview(), GuidePage(), Setup()
        self.board, self.analysis, self.history = Board(), AnalysisPage(), ArchivePage()
        for page in (self.home, self.guide, self.setup, self.board, self.analysis, self.history):
            self.stack.addWidget(scroll(page))
        self.home.guide.connect(self.show_guide)
        self.home.configure.connect(self.configure)
        self.home.analyse.connect(lambda i: self.show_batch(self.latest, "analyse", i))
        self.home.replay.connect(lambda i: self.show_batch(self.latest, "replay", i))
        self.home.history.connect(lambda: self.switch(5))
        self.guide.configure.connect(self.configure)
        self.setup.start.connect(self.start)
        self.board.configure.connect(lambda: self.configure("tide"))
        self.board.completed.connect(self.complete)
        self.board.failed.connect(self.fail)
        self.board.stop.clicked.connect(lambda: self.switch(2))
        self.board.analyse.connect(lambda i: self.show_batch(self.board.batch, "analyse", i))
        self.analysis.replay.connect(lambda i: self.show_batch(self.current, "replay", i))
        self.history.openBatch.connect(self.select_history)
        self.history.old.connect(
            lambda: self.open(self.root / "实验结果" if (self.root / "实验结果").exists() else self.root)
        )
        self.refresh()
        self.switch(0)

    def sidebar(self):
        rail = QFrame(objectName="oceanRail")
        rail.setFixedWidth(197)
        box = vbox(rail, 14, 6)
        brand = row(9)
        brand.setContentsMargins(6, 13, 3, 19)
        mark = label()
        mark.setPixmap(logo(33))
        brand.addWidget(mark)
        brand.addWidget(label("SkillRebuild", "brandText"))
        brand.addStretch()
        box.addLayout(brand)
        self.nav = []
        for i, (title, sign) in enumerate(PAGES):
            if i == 0 or i == 2:
                box.addSpacing(10)
                box.addWidget(text("   研究" if i == 0 else "   实验", 12, "#91a8cc", 600))
                box.addSpacing(1)
            b = button("    " + title, lambda _, j=i: self.switch(j), "oceanNav", sign, "#c6d6f4")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.TabFocus)
            b.setIconSize(QSize(19, 19))
            box.addWidget(b)
            self.nav.append(b)
        box.addStretch()
        return rail

    def show_guide(self):
        self.guide.select(0)
        self.switch(1)

    def switch(self, index):
        if index == 5:
            self.refresh()
        if index != 3 and not self.board.process:
            self.board.pause()
        self.stack.setCurrentIndex(index)
        self.stack.currentWidget().verticalScrollBar().setValue(0)
        for i, btn in enumerate(self.nav):
            btn.setChecked(index == i)
            btn.setIcon(icon(PAGES[i][1], "white" if index == i else "#bfd1ec", 19))
        self.title.setText(PAGES[index][0])
        self.nav[index].setFocus(Qt.OtherFocusReason)
        self.topbar()

    def topbar(self):
        index = self.stack.currentIndex()
        live = self.board.process is not None
        self.status.setVisible(live and index != 3)
        self.setup.go.setEnabled(not live)
        self.setup.go.setText("已有实验在运行" if live else "  开始演算")
        self.create.setVisible(index != 2 and not live)
        self.refresh_button.setVisible(index == 5)
        batch = self.board.batch if index == 3 else self.current if index == 4 else None
        self.batch_name.setText(f"本地模拟   /   {batch['started']}" if batch else "")
        self.files.setVisible(bool(batch) and (self.root / "复现实验" / batch["id"]).is_dir())

    def refresh(self):
        try:
            batches = ocean_archive.list_batches(self.root)
            self.latest = ocean_archive.load(self.root, batches[0]["id"]) if batches else None
        except (OSError, ValueError) as exc:
            self.fail(str(exc))
            return
        self.history.refresh(batches)
        self.home.refresh(len(batches), self.latest)
        if self.current is None and self.latest:
            self.current = self.latest
            self.analysis.load(self.current)
            if not self.board.process:
                self.board.replay(self.current)

    def configure(self, key):
        self.setup.select(key)
        self.switch(2)

    def start(self, params):
        if self.board.process:
            self.switch(3)
            return
        self.board.begin(params)
        self.switch(3)

    def complete(self, batch):
        foreground = self.stack.currentIndex() == 3
        self.current = batch
        self.board.replay(batch, 0, last=True)
        self.analysis.load(batch)
        try:
            ocean_archive.save(self.root, batch)
        except (ValueError, OSError) as exc:
            self.fail(f"本次结果只保留在当前窗口，未写入磁盘。{exc}")
        else:
            self.refresh()
        if foreground:
            self.switch(3)
        else:
            self.topbar()

    def fail(self, message):
        self.topbar()
        QMessageBox.warning(self, "实验工作台", message)

    def select_history(self, batch_id, action):
        try:
            batch = ocean_archive.load(self.root, batch_id)
        except (OSError, ValueError) as exc:
            self.fail(f"无法读取此批次，请刷新实验记录。{exc}")
            return
        self.show_batch(batch, action, 0)

    def show_batch(self, batch, action, index):
        if not batch:
            return
        if action == "folder":
            self.open(self.root / "复现实验" / batch["id"])
        elif action == "reuse":
            self.setup.budget.setValue(batch["budget"])
            self.setup.seed.setValue(batch["seed"])
            self.setup.trials.setCurrentIndex(self.setup.trials.findData(batch["trials"]))
            self.configure(batch["skills"][0] if len(batch["skills"]) == 1 else "all")
        elif action == "replay":
            if self.board.process:
                self.switch(3)
                QMessageBox.information(self, "实验进行中", "请完成或停止当前演算后再打开回放。")
                return
            self.board.replay(batch, index)
            self.switch(3)
        elif action == "analyse":
            self.current = batch
            self.analysis.load(batch, index)
            self.switch(4)

    def open_current(self):
        batch = self.board.batch if self.stack.currentIndex() == 3 else self.current
        if batch:
            self.open(self.root / "复现实验" / batch["id"])

    def open(self, path):
        if not path.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.fail(f"无法打开目录 {path}")

    def closeEvent(self, event):
        if self.board.process:
            was_playing = self.board.timer.isActive()
            self.board.pause()
            if (
                QMessageBox.question(
                    self,
                    "实验尚未完成",
                    "关闭将停止本次演算。只有完整批次会保存，确定关闭吗？",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                event.ignore()
                if was_playing:
                    self.board.toggle()
                return
        self.board.timer.stop()
        event.accept()
