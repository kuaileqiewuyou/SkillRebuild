"""Model consent, per-run masked secrets and background job progress."""

import os

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import QDialog, QLineEdit, QProgressBar, QWidget

from . import jobs
from .theme import button, divider, label, row, scroll, vbox
from .workbench import MODES
from skillrebuild.model_config import ROLES, comparable, local_endpoints
from skillrebuild.model_study import Plan
from skillrebuild.quiz_model import ModelError


class Confirm(QDialog):
    def __init__(self, parent, mode, config, params, resume):
        super().__init__(parent)
        self.setWindowTitle("确认模型请求")
        self.setMinimumWidth(555)
        body = vbox(self, 22, 16)
        groups = {}
        for role, name in config["agents"].items():
            groups.setdefault(name, []).append(ROLES[role])
        if mode == "check":
            headline = f"检查连接   ·   共 {len(groups)} 次请求"
            caption = "每份已绑定的模型配置发送一道数字选择题，不计入实验结果。"
        else:
            plan = Plan(mode == "pilot", *params)
            headline = f"{MODES[mode][0]}   ·   最多 {plan.upper:,} 次模型请求"
            caption = (
                f"题序种子 {plan.seed}，每组预算 {plan.limit}，观测点 {', '.join(map(str, plan.points))}。"
                f"开发阶段共调用目标 Agent {plan.limit * 2 * plan.trials * len(plan.skills)} 次。"
                "目标模型接收自建 Skill 和题目。影子模型根据开发题、最终答案和本组记录编写 Skill。"
                "生成的版本保存在本机。"
            )
        body.addWidget(label(headline, "section"))
        body.addWidget(label(caption, "muted", True))
        body.addWidget(divider())
        controls = QWidget()
        details = vbox(controls, 0, 11)
        self.keys = {}
        for name, roles in groups.items():
            prof = config["models"][name]
            details.addWidget(label(f"{name}   ·   {'、'.join(roles)}", wrap=True))
            note = prof["model"] + "    " + prof["base_url"]
            env = prof["key_env"]
            if env:
                note += f"    密钥来自 {env}"
                if not os.environ.get(env) and env not in self.keys:
                    self.keys[env] = None
            details.addWidget(label(note, "muted", True))
        if not comparable(config):
            details.addWidget(label("各组的配置有差异，请留意比较条件。", "muted"))
        for env in self.keys:
            field = QLineEdit()
            field.setEchoMode(QLineEdit.Password)
            field.setPlaceholderText(f"{env} 未设置，请输入本次密钥（不保存）")
            field.setAccessibleName(env)
            details.addWidget(field)
            self.keys[env] = field
        area = scroll(controls)
        area.setStyleSheet("QScrollArea > QWidget > QWidget {background:white;}")
        area.setMinimumHeight(
            min(330, max(80, details.heightForWidth(490) + 4, details.sizeHint().height() + 4))
        )
        body.addWidget(area)
        if resume:
            body.addWidget(
                label(
                    f"续跑 {resume.name}。将核对并复用先前的响应。断线前未收到响应的请求可能已计费。",
                    "muted",
                    True,
                )
            )
        warning = ("均为本机接口。请确认推理服务也在本地运行。"
                   if local_endpoints(config) else
                   "含非本机接口，题目与对应角色的材料将发送至所选服务，可能收费。请与全本地实验分开记录。")
        note = label(warning, wrap=True)
        note.setStyleSheet("color:#a45d10;")
        body.addWidget(note)
        foot = row()
        foot.addStretch()
        cancel = button("取消", self.reject)
        cancel.setDefault(True)
        self.confirm = button("确认调用", self.accept, "primary")
        self.confirm.setAutoDefault(False)
        foot.addWidget(cancel)
        foot.addWidget(self.confirm)
        body.addLayout(foot)
        for field in self.keys.values():
            field.textChanged.connect(self.validate)
        self.validate()

    def validate(self):
        self.confirm.setEnabled(all(f.text().strip() for f in self.keys.values()))

    def take(self):
        values = {k: f.text() for k, f in self.keys.items()}
        for f in self.keys.values():
            f.clear()
        return values


class Task(QThread):
    progress = Signal(int, int, str)

    def __init__(self, args):
        super().__init__()
        self.args = args
        self.status = "error"
        self.path = None
        self.message = "请检查本地安装和实验参数。"

    def run(self):
        try:
            self.path, self.message = jobs.run_job(
                *self.args, self.progress.emit, self.isInterruptionRequested
            )
            self.status = "done"
        except jobs.Cancelled:
            self.status = "stopped"
            self.message = (
                "已停止。"
                if self.args[0] in ("offline", "check")
                else "已停止。已收到的模型响应将保留在相应批次中。"
            )
        except (ModelError, ValueError, OSError) as exc:
            self.message = str(exc)
        except Exception as exc:
            self.message = f"实验无法完成（{type(exc).__name__}），请检查本地安装和批次数据。"
        finally:
            self.args[2].clear()
            self.args = None


class Running(QDialog):
    def __init__(self, parent, args):
        super().__init__(parent)
        self.setWindowTitle("SkillRebuild")
        self.setMinimumWidth(465)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.worker = Task(args)
        self.mode = args[0]
        self.stopping = False
        self.worker.progress.connect(self.progress)
        self.worker.finished.connect(self.accept)
        box = vbox(self, 24, 18)
        self.title = label("准备运行…", "section", True)
        box.addWidget(self.title)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        box.addWidget(self.bar)
        foot = row()
        self.detail = label("", "muted", True)
        foot.addWidget(self.detail, 1)
        self.stop = button("停止", self.reject)
        foot.addWidget(self.stop)
        box.addLayout(foot)

    def run(self):
        self.worker.start()
        self.exec()
        self.worker.wait()
        return self.worker.status, self.worker.path, self.worker.message

    def progress(self, done, upper, detail):
        self.bar.setRange(0, upper)
        self.bar.setValue(done)
        if not self.stopping:
            self.title.setText(detail)
            self.detail.setText(f"已处理 {done:,} 次   ·   上限 {upper:,} 次")

    def reject(self):
        if self.worker.isRunning():
            self.stopping = True
            self.worker.requestInterruption()
            self.stop.setEnabled(False)
            self.title.setText("正在停止…")
            self.detail.setText("当前步骤结束后停止，不会再发起新请求。")
        else:
            super().reject()
