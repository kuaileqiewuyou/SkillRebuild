"""SkillRebuild main window."""

from PySide6.QtCore import QTimer, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QWidget,
)

from skillrebuild.model_config import CONFIG_PATH, read_config, validate_config
from skillrebuild.model_study import Plan
from skillrebuild.paths import ROOT
from . import history
from .art import BLUE, MUTED, icon, logo, shore
from .dialogs import Confirm, Running
from .model_page import ModelPage
from .records import Records, open_path
from .theme import button, label, row, scroll, vbox
from .workbench import Workbench


PAGES = (("实验工作台", "desk"), ("模型配置", "settings"), ("实验记录", "history"))


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SkillRebuild  ·  独立 Agent 实验平台")
        self.setWindowIcon(QIcon(logo(64)))
        self.setMinimumSize(1000, 610)
        area = self.screen().availableGeometry()
        self.resize(min(1210, area.width() - 35), min(825, area.height() - 48))
        base = QWidget(objectName="surface")
        self.setCentralWidget(base)
        root = QHBoxLayout(base)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.sidebar())
        body = vbox(None, 0, 19)
        body.setContentsMargins(30, 23, 30, 26)
        root.addLayout(body, 1)
        bar = row()
        self.heading = label("", "heading")
        bar.addWidget(self.heading)
        bar.addStretch()
        self.notice = label("", "muted", True)
        self.notice.setStyleSheet("color:#0a806e;")
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.notice.clear)
        bar.addWidget(self.notice)
        self.model_link = button("", lambda: self.switch(1), symbol="chip")
        bar.addWidget(self.model_link)
        body.addLayout(bar)
        self.stack = QStackedWidget()
        self.home, self.models, self.records = Workbench(), ModelPage(), Records()
        self.stack.addWidget(scroll(self.home))
        self.stack.addWidget(self.models)
        self.stack.addWidget(scroll(self.records))
        body.addWidget(self.stack, 1)
        self.home.start.connect(self.launch)
        self.models.saved.connect(self.update_status)
        self.models.checkRequested.connect(lambda: self.launch("check"))
        self.records.refreshed.connect(self.refresh)
        self.records.resume.connect(lambda b: self.launch(b.mode, b))
        self.records.selected.connect(self.show_plot)
        self.home.plot.details.connect(self.show_batch)
        self.switch(0)
        self.refresh()

    def sidebar(self):
        rail = QFrame(objectName="rail")
        rail.setFixedWidth(201)
        box = vbox(rail)
        brand = row(9)
        brand.setContentsMargins(19, 27, 10, 30)
        mark = label()
        mark.setPixmap(logo(36))
        brand.addWidget(mark)
        brand.addWidget(label("SkillRebuild", "wordmark"))
        brand.addStretch()
        box.addLayout(brand)
        nav = vbox(None, 13, 6)
        nav.setContentsMargins(13, 0, 14, 0)
        self.nav = []
        for i, (title, sign) in enumerate(PAGES):
            b = button("   " + title, lambda _, index=i: self.switch(index), "nav", sign)
            b.setCheckable(True)
            b.setIconSize(QSize(20, 20))
            nav.addWidget(b)
            self.nav.append(b)
        box.addLayout(nav)
        box.addStretch()
        box.addWidget(shore())
        links = vbox(None, 13, 1)
        links.setContentsMargins(13, 3, 14, 16)
        links.addWidget(button("   项目目录", lambda: open_path(self, ROOT), "nav", "folder"))
        links.addWidget(button("   使用说明", self.guide, "nav", "help"))
        box.addLayout(links)
        return rail

    def guide(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("SkillRebuild 使用说明")
        dlg.setFixedWidth(590)
        body = vbox(dlg, 24, 12)
        for heading, content in (
            (
                "目标与影子 Agent",
                "目标 Agent 按自建 Skill 答题。两组影子 Agent 只看到目标的最终答复，各自分析差异并编写 SKILL.md。基线组按当前题比较，RSI 组同时复查历史功能项。无技能对照只参加留出评分。",
            ),
            (
                "模型配置",
                "填写兼容 Chat Completions 的接口根地址和模型 ID。需要密钥时填环境变量名，如 LAB_API_KEY。变量不存在时，确认调用前可临时输入密钥。",
            ),
            (
                "试跑与完整实验",
                f"先检查连接，再用模型试跑潮位分区。默认试跑最多 {Plan(pilot=True).upper:,} 次请求，完整实验最多 {Plan().upper:,} 次。目标预算按技能、题序和方法分别计算。所有开发结束后再统一评分。",
            ),
            (
                "查看结果",
                "相对恢复率 =（更新组答对数 − 无技能组答对数）÷（原始技能组答对数 − 无技能组答对数）。分母非正的题序不计入均值。将指针移到曲线上可查看各观测点。",
            ),
            (
                "中断和导出",
                "可续跑同版本、同配置的未完成批次。选择已完成的模型批次，点“Skill 版本”查看每轮差异、候选与保留的正文。可导出三份 TSV 数据。旧规则模拟记录仅供回看。",
            ),
        ):
            body.addWidget(label(heading, "section"))
            body.addWidget(label(content, "muted", True))
        action = row()
        action.addStretch()
        action.addWidget(button("知道了", dlg.accept, "primary"))
        body.addLayout(action)
        dlg.exec()

    def update_status(self):
        try:
            validate_config(read_config())
            text = "模型已配置"
        except (ValueError, OSError, KeyError, TypeError):
            text = "配置待检查" if CONFIG_PATH.exists() else "模型未配置"
        self.model_link.setText("  " + text + "  ›")

    def switch(self, index):
        for j, btn in enumerate(self.nav):
            btn.setChecked(j == index)
            btn.setIcon(icon(PAGES[j][1], BLUE if j == index else MUTED, 20))
        self.heading.setText(PAGES[index][0])
        self.notice.clear()
        self.stack.setCurrentIndex(index)
        self.model_link.setVisible(index == 0)
        if index == 0:
            self.update_status()
        if index == 2:
            self.records.load(history.scan(ROOT))

    def show_batch(self, batch):
        self.switch(2)
        self.records.load(self.records.batches, batch.folder)

    def show_plot(self, batch):
        self.switch(0)
        self.home.plot.load(batch)
        self.stack.currentWidget().ensureWidgetVisible(self.home.plot)

    def refresh(self, select=None):
        batches = history.scan(ROOT)
        self.records.load(batches, select)
        active = next((b for b in batches if b.complete and b.folder == select), None)
        self.home.plot.load(active or next((b for b in batches if b.complete), None))

    def launch(self, mode, batch=None):
        config, secrets = None, {}
        params = (batch.seed, batch.budget, batch.interval) if batch else self.home.params()
        resume = batch.folder if batch else False
        if mode not in ("pilot", "full", "check"):
            return
        if self.models.is_dirty():
            self.switch(1)
            QMessageBox.information(self, "有未保存的更改", "请先保存当前模型配置，再启动实验。")
            return
        try:
            config = read_config()
            validate_config(config)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            self.switch(1)
            self.models.fields["model"].setFocus()
            QMessageBox.information(self, "请先配置模型", str(exc))
            return
        confirm = Confirm(self, mode, config, params, resume)
        accepted = confirm.exec()
        secrets = confirm.take()
        confirm.deleteLater()
        if not accepted:
            secrets.clear()
            return

        dialog = Running(self, (mode, config, secrets, *params, resume))
        status, path, note = dialog.run()
        dialog.deleteLater()
        self.refresh(path.parent if path else None)
        if status == "done" and path:
            self.switch(0)
            self.stack.currentWidget().ensureWidgetVisible(self.home.plot)
            self.notice.setText(note)
            self.timer.start(9000)
        elif status == "done":
            QMessageBox.information(self, "连接检查完成", note)
        elif status == "stopped":
            QMessageBox.information(self, "已停止", note)
        else:
            QMessageBox.warning(self, "未能完成", note)

    def closeEvent(self, event):
        if self.models.is_dirty():
            answer = QMessageBox.question(
                self,
                "未保存的配置",
                "模型配置有未保存的修改。退出前保存吗？",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                QMessageBox.Cancel,
            )
            if answer == QMessageBox.Cancel or (answer == QMessageBox.Save and not self.models.save()):
                event.ignore()
                return
        event.accept()
