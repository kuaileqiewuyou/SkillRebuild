"""本地模型配置编辑器。连接检查由主窗口确认并运行。"""

import re
from copy import deepcopy

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from skillrebuild.model_config import CONFIG_PATH, ROLES, read_config, save_config, validate_config


class _Picker(QComboBox):
    """滚动页面时不更改模型或角色。"""

    def __init__(self):
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(6)

    def wheelEvent(self, event):
        event.ignore()


def _button(text, slot, style=""):
    button = QPushButton(text)
    button.setObjectName(style)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(slot)
    return button


def _card():
    card = QFrame(objectName="card")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(22, 18, 22, 18)
    layout.setSpacing(14)
    return card, layout


class ModelPage(QWidget):
    saved = Signal()
    checkRequested = Signal()

    def __init__(self):
        super().__init__()
        self._baseline = None
        self._draft = {}
        self._active = ""
        self.fields = {}
        self.roles = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(self._profile_card())
        layout.addWidget(self._roles_card())
        layout.addStretch()
        scroll.setWidget(body)
        body.setAutoFillBackground(False)
        root.addWidget(scroll, 1)
        self._editor = scroll

        actions = QHBoxLayout()
        actions.setSpacing(12)
        self.status = QLabel(objectName="muted")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        actions.addWidget(self.status, 1)
        self.retry = _button("重新读取", self._load)
        self.check_button = _button("保存并检查连接", self._check)
        self.check_button.setToolTip("只检查已分配给角色的配置，每份配置发送一道题。")
        self.save_button = _button("保存配置", self.save, "primary")
        for button in (self.retry, self.check_button, self.save_button):
            actions.addWidget(button)
        root.addLayout(actions)
        self._load()

    def _profile_card(self):
        card, layout = _card()
        bar = QHBoxLayout()
        bar.setSpacing(12)
        bar.addWidget(QLabel("模型服务", objectName="section"))
        self.picker = _Picker()
        self.picker.setAccessibleName("当前模型配置")
        self.picker.currentTextChanged.connect(self._select)
        bar.addWidget(self.picker, 1)
        bar.addWidget(_button("新增配置", self._add))
        self.remove_button = _button("移除", self._remove)
        bar.addWidget(self.remove_button)
        layout.addLayout(bar)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        for col, weight in enumerate((9, 3, 4, 3)):
            grid.setColumnStretch(col, weight)
        items = (
            ("base_url", "接口根地址", "https://api.example.com/v1", 0, 0, 1),
            ("model", "模型 ID", "填写服务商提供的模型名称", 0, 1, 3),
            ("key_env", "密钥环境变量名", "如 LAB_API_KEY，本机免密可留空", 3, 0, 1),
            ("temperature", "温度", "0 – 2", 3, 1, 1),
            ("max_tokens", "输出上限（Token）", "16 – 32768", 3, 2, 1),
            ("timeout", "超时（秒）", "1 – 3600", 3, 3, 1),
        )
        for key, title, tip, row, col, width in items:
            field = QLineEdit()
            field.setAccessibleName(title)
            field.setPlaceholderText(tip)
            field.setToolTip(tip)
            field.textChanged.connect(self._changed)
            self.fields[key] = field
            grid.addWidget(QLabel(title), row, col, 1, width)
            grid.addWidget(field, row + 1, col, 1, width)
        grid.setRowMinimumHeight(2, 1)
        layout.addLayout(grid)
        hint = QLabel(
            "使用兼容 Chat Completions 的服务，地址通常以 /v1 结尾。这里只填变量名，请勿粘贴密钥。",
            objectName="muted",
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _roles_card(self):
        card, layout = _card()
        bar = QHBoxLayout()
        bar.setSpacing(16)
        bar.addWidget(QLabel("Agent 角色分配", objectName="section"))
        self.hint = QLabel(objectName="muted")
        self.hint.setWordWrap(True)
        bar.addWidget(self.hint, 1)
        bar.addWidget(_button("全部使用当前配置", self._share, "link"))
        layout.addLayout(bar)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        hints = {
            "original": "按原始 Skill 答题",
            "plain": "不加载 Skill，独立答题",
            "basic": "依据当前题比较候选版本",
            "review": "复查已通过的功能项",
        }
        for col, (role, title) in enumerate(ROLES.items()):
            box = _Picker()
            box.setAccessibleName(title)
            box.currentTextChanged.connect(self._changed)
            self.roles[role] = box
            grid.setColumnStretch(col, 1)
            grid.addWidget(QLabel(title), 0, col)
            grid.addWidget(box, 1, col)
            hint = QLabel(hints[role], objectName="small")
            hint.setWordWrap(True)
            grid.addWidget(hint, 2, col)
        layout.addLayout(grid)
        note = QLabel(
            "两组影子 Agent 分别从空白 Skill 开始，根据开发题的最终答案独立编写和更新 SKILL.md。"
            "为便于对照，建议四个角色使用相同的模型和参数。",
            objectName="muted",
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        return card

    def _load(self):
        try:
            config = read_config()
        except (ValueError, OSError, TypeError, KeyError) as exc:
            self.status.setText(f"请检查 {CONFIG_PATH.name} 后重新读取。{exc}")
            self.status.setToolTip(str(CONFIG_PATH))
            self.status.setStyleSheet("color: #a9482a;")
            self._editor.hide()
            self.retry.show()
            self.check_button.hide()
            self.save_button.hide()
            return
        self.retry.hide()
        self._editor.show()
        self.check_button.show()
        self.save_button.show()
        self._source = config
        self._draft = {
            "models": {name: {k: str(v) for k, v in p.items()} for name, p in config["models"].items()},
            "agents": config["agents"].copy(),
        }
        self._baseline = deepcopy(self._draft)
        self._refresh(next(iter(self._draft["models"])))

    def _refresh(self, active):
        for role, box in self.roles.items():
            with QSignalBlocker(box):
                box.clear()
                box.addItems(list(self._draft["models"]))
                box.setCurrentText(self._draft["agents"][role])
        with QSignalBlocker(self.picker):
            self.picker.clear()
            self.picker.addItems(list(self._draft["models"]))
            self.picker.setCurrentText(active)
        self.remove_button.setEnabled(self.picker.count() > 1)
        self._select(active)

    def _select(self, name):
        self._active = name
        for key, field in self.fields.items():
            with QSignalBlocker(field):
                field.setText(self._draft["models"][name][key])
                field.setCursorPosition(0)
        self._changed()

    def _changed(self):
        self._draft["models"][self._active] = {k: w.text() for k, w in self.fields.items()}
        self._draft["agents"] = {k: w.currentText() for k, w in self.roles.items()}
        selected = set(self._draft["agents"].values())
        shared = selected == {self._active}
        if self._active not in selected:
            self.hint.setText("当前配置未分配，检查连接时会跳过它")
        elif shared:
            self.hint.setText("共用模型配置，角色上下文相互独立")
        else:
            self.hint.setText("使用多份配置，请留意各组的模型与参数差异")
        self.hint.setStyleSheet("color: #127161;" if shared else "color: #a05b13;")
        self.status.setToolTip(str(CONFIG_PATH))
        if self.is_dirty():
            self.status.setText("有未保存的更改")
            self.status.setStyleSheet("color: #a05b13;")
        else:
            self.status.setText("保存到本机，检查连接前会再次确认。")
            self.status.setStyleSheet("")

    def is_dirty(self):
        return self._baseline is not None and self._draft != self._baseline

    def _add(self):
        name, ok = QInputDialog.getText(self, "新增配置", "配置名（如 local2）")
        if not ok:
            return
        name = name.strip()
        models = self._draft["models"]
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,39}", name) or name in models:
            QMessageBox.warning(
                self,
                "配置名不可用",
                "请用未重复的配置名，英文字母开头，最多 40 位，可含数字、短横线和下划线。",
            )
            return
        models[name] = dict(
            base_url="http://127.0.0.1:11434/v1",
            model="",
            key_env="",
            temperature="0.0",
            max_tokens="512",
            timeout="90",
        )
        self._refresh(name)
        self.fields["model"].setFocus()

    def _remove(self):
        models = self._draft["models"]
        if len(models) <= 1:
            return
        replacement = next(name for name in models if name != self._active)
        answer = QMessageBox.question(
            self,
            "移除配置",
            f"移除 {self._active}？使用它的角色将改用 {replacement}。保存配置后生效。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            del models[self._active]
            agents = self._draft["agents"]
            for role, name in agents.items():
                if name == self._active:
                    agents[role] = replacement
            self._refresh(replacement)

    def _share(self):
        for box in self.roles.values():
            box.setCurrentText(self._active)

    def _config(self):
        profiles = {}
        for name, draft in self._draft["models"].items():
            values = {key: text.strip() for key, text in draft.items()}
            try:
                for key in ("temperature", "timeout", "max_tokens"):
                    if key == "max_tokens" or re.fullmatch(r"[0-9]+", values[key]):
                        values[key] = int(values[key])
                    else:
                        values[key] = float(values[key])
            except ValueError:
                self.picker.setCurrentText(name)
                self.fields[key].setFocus()
                raise ValueError("请填写有效的数值，输出上限需为整数。") from None
            try:
                validate_config({"models": {name: values}, "agents": dict.fromkeys(ROLES, name)})
            except ValueError:
                self.picker.setCurrentText(name)
                raise
            profiles[name] = values
        return {"models": profiles, "agents": self._draft["agents"].copy()}

    def save(self):
        if self._baseline is None:
            return False
        try:
            config = self._config()
            if read_config() != self._source:
                raise ValueError("配置文件已在其他窗口更改。请重新打开桌面应用核对配置，以免覆盖原文件。")
            save_config(config)
        except (ValueError, OSError, TypeError, KeyError) as exc:
            QMessageBox.warning(self, "未保存配置", str(exc))
            return False
        self._source = config
        self._baseline = deepcopy(self._draft)
        self.status.setText("配置已保存至本机")
        self.status.setStyleSheet("color: #127161;")
        self.saved.emit()
        return True

    def _check(self):
        if self.save():
            self.checkRequested.emit()
