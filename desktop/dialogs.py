"""Model consent, per-run masked secrets and background job progress."""

import os

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import QDialog, QLineEdit, QProgressBar, QWidget

from . import jobs
from .theme import button, divider, label, row, scroll, vbox
from .actors import ACTORS, SUBJECTS
from .activity import LiveBoard, describe
from skillrebuild.model_config import comparable, key_slot, local_endpoints
from skillrebuild.model_study import Plan
from skillrebuild.quiz_model import ModelError


class Confirm(QDialog):
    def __init__(self, parent, mode, config, params, resume, only_skill=None):
        super().__init__(parent)
        self.setWindowTitle("确认模型请求")
        self.setMinimumWidth(555)
        body = vbox(self, 22, 16)
        groups = {}
        for role, name in config["agents"].items():
            groups.setdefault(name, []).append(ACTORS[role][0])
        if mode == "check":
            headline = f"检查连接   ·   共 {len(groups)} 次请求"
            caption = "每份已绑定的模型配置发送一道数字选择题，不计入实验结果。"
        else:
            plan = Plan(mode == "pilot", *params, only_skill)
            headline = f"{plan.title}   ·   最多 {plan.upper:,} 次模型请求"
            skills = "、".join(SUBJECTS[s] for s in plan.skills)
            repeat = "只跑一次" if plan.pilot else "每项重复 3 次"
            caption = (
                f"{skills}，{repeat}。两个影子每次各学 {plan.limit} 轮，"
                f"最后用 {6 if plan.pilot else 24} 道新题测试。\n"
                "目标会收到题目和原始 Skill。影子对照目标的答案更新自己的 Skill，过程保存在本机。"
            )
        body.addWidget(label(headline, "section"))
        body.addWidget(label(caption, "muted", True))
        body.addWidget(divider())
        controls = QWidget()
        details = vbox(controls, 0, 11)
        self.keys = {}
        for name, roles in groups.items():
            prof = config["models"][name]
            assignment = "四个角色共用同一模型，各自独立作答" if len(groups) == 1 else f"{name}   ·   {'、'.join(roles)}"
            details.addWidget(label(assignment, wrap=True))
            note = prof["model"] + "    " + prof["base_url"]
            slot = key_slot(name, prof)
            prompt = ""
            if prof.get("key_id"):
                note += "    API 密钥已保存在 Windows"
            elif slot and slot.startswith("@"):
                prompt = f"配置 {name} 的 API 密钥"
            elif slot:
                note += f"    密钥来自环境变量 {slot}"
                if not os.environ.get(slot):
                    prompt = f"{slot} 未设置，请输入 API 密钥"
            details.addWidget(label(note, "muted", True))
            if prompt and slot not in self.keys:
                field = QLineEdit()
                field.setEchoMode(QLineEdit.Password)
                field.setPlaceholderText(f"{prompt}（仅本次使用，不保存）")
                field.setAccessibleName(prompt)
                details.addWidget(field)
                self.keys[slot] = field
        if not comparable(config):
            details.addWidget(label("各组的配置有差异，请留意比较条件。", "muted"))
        area = scroll(controls)
        area.setStyleSheet("QScrollArea > QWidget > QWidget {background:white;}")
        area.setMinimumHeight(
            min(330, max(80, details.heightForWidth(490) + 4, details.sizeHint().height() + 4))
        )
        area.setMaximumHeight(area.minimumHeight())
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
        values = {k: f.text().strip() for k, f in self.keys.items()}
        for f in self.keys.values():
            f.clear()
        return values


class Task(QThread):
    progress = Signal(int, int, str)
    activity = Signal(object)

    def __init__(self, args, only_skill=None):
        super().__init__()
        self.args = args
        self.only_skill = only_skill
        self.status = "error"
        self.path = None
        self.message = "请检查本地安装和实验参数。"

    def run(self):
        try:
            self.path, self.message = jobs.run_job(
                *self.args, self.progress.emit, self.isInterruptionRequested,
                activity=self.activity.emit, only_skill=self.only_skill,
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
    def __init__(self, parent, args, only_skill=None):
        super().__init__(parent)
        self.setWindowTitle("SkillRebuild")
        self.setMinimumWidth(465)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.worker = Task(args, only_skill)
        self.mode = args[0]
        self.stopping = False
        self.worker.progress.connect(self.progress)
        self.worker.finished.connect(self.accept)
        box = vbox(self, 22, 12)
        self.title = label("准备运行…", "section", True)
        box.addWidget(self.title)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        box.addWidget(self.bar)
        self.board = None
        self.resuming = bool(args[-1])
        if self.mode != "check":
            self.setWindowTitle("SkillRebuild  ·  观察学习过程")
            self.resize(min(940, parent.width()-32), min(715, parent.height()-16))
            self.board = LiveBoard(Plan(self.mode == "pilot", *args[3:6], only_skill))
            self.worker.activity.connect(self.update_activity)
            box.addWidget(scroll(self.board), 1)
            box.addWidget(divider())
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

    def update_activity(self, event):
        self.board.receive(event)
        self.bar.setRange(0, self.board.total_units)
        self.bar.setValue(self.board.finished_units)
        if not self.stopping:
            self.title.setText(describe(event))

    def progress(self, done, upper, detail):
        if not self.board:
            self.bar.setRange(0, upper)
            self.bar.setValue(done)
        if not self.stopping:
            if not self.board or done == 0:
                self.title.setText(detail)
            if not self.board:
                self.detail.setText(f"已检查 {done} / {upper} 个配置")
            elif self.resuming:
                self.detail.setText(f"已处理 {done:,} 条记录，含复用记录   ·   最多 {upper:,} 条")
            else:
                self.detail.setText(f"已完成 {done:,} 次模型请求   ·   最多 {upper:,} 次")

    def reject(self):
        if self.worker.isRunning():
            self.stopping = True
            self.worker.requestInterruption()
            self.stop.setEnabled(False)
            self.title.setText("正在停止…")
            self.detail.setText("当前步骤结束后停止，不会再发起新请求。")
        else:
            super().reject()
