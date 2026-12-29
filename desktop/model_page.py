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

from skillrebuild.model_config import CONFIG_PATH, ROLES, default_profile, read_config, save_editor, validate_config

from .art import BLUE, glyph


ROLE_INFO = {
    "original": ("目标 Agent", "用原始技能作答，给出示范。"),
    "basic": ("影子 A · 基础学习", "学习示范，用当前题检验新技能。"),
    "review": ("影子 B · 带复查", "学习示范，再检查旧题有没有答错。"),
    "plain": ("无技能对照", "直接答题，看看模型原本会多少。"),
}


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
        self._tokens = {}
        self._env_mode = set()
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
        self.profile_card = self._profile_card()
        layout.addWidget(self.profile_card)
        self.roles_card = self._roles_card()
        layout.addWidget(self.roles_card)

        actions = QHBoxLayout()
        actions.setSpacing(12)
        self.status = QLabel(objectName="muted")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        actions.addWidget(self.status, 1)
        self.retry = _button("重新读取", self._load)
        self.check_button = _button("保存并检查连接", self._check)
        self.check_button.setToolTip("确认后，每份分配给角色的配置会收到一道测试题。")
        self.save_button = _button("保存配置", self.save, "primary")
        for button in (self.retry, self.check_button, self.save_button):
            actions.addWidget(button)
        layout.addLayout(actions)
        layout.addStretch()
        scroll.setWidget(body)
        body.setAutoFillBackground(False)
        root.addWidget(scroll, 1)
        self._load()

    def _profile_card(self):
        card, layout = _card()
        bar = QHBoxLayout()
        bar.setSpacing(12)
        chip = QLabel()
        chip.setPixmap(glyph("chip", BLUE, 20))
        bar.addWidget(chip)
        bar.addWidget(QLabel("连接模型", objectName="section"))
        bar.addStretch()
        self.picker = _Picker()
        self.picker.setAccessibleName("当前模型配置")
        self.picker.currentTextChanged.connect(self._select)
        bar.addWidget(self.picker, 2)
        bar.addWidget(_button("＋ 新增模型", self._add, "link"))
        self.remove_button = _button("移除", self._remove)
        bar.addWidget(self.remove_button)
        layout.addLayout(bar)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        for col, weight in enumerate((1, 1)):
            grid.setColumnStretch(col, weight)
        items = (
            ("base_url", "接口根地址", "https://api.example.com/v1", 0, 0, 2),
            ("model", "模型 ID", "填写服务商提供的模型 ID", 3, 0, 1),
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
        key_bar = QHBoxLayout()
        self.key_label = QLabel("API 密钥")
        key_bar.addWidget(self.key_label)
        key_bar.addStretch()
        self.clear_key = _button("清除已存密钥", self._forget_key, "link")
        self.change_mode = _button("使用环境变量", self._toggle_mode, "link")
        key_bar.addWidget(self.clear_key)
        key_bar.addWidget(self.change_mode)
        grid.addLayout(key_bar, 3, 1)
        token = self.fields["api_key"] = QLineEdit()
        token.setAccessibleName("API 密钥")
        token.setEchoMode(QLineEdit.EchoMode.Password)
        token.textChanged.connect(self._changed)
        grid.addWidget(token, 4, 1)
        self.env_field = QLineEdit()
        self.env_field.setAccessibleName("密钥环境变量名")
        self.env_field.setPlaceholderText("如 LAB_API_KEY")
        self.env_field.textChanged.connect(self._changed)
        grid.addWidget(self.env_field, 4, 1)
        grid.setRowMinimumHeight(2, 1)
        layout.addLayout(grid)
        hint = QLabel(
            "接口需兼容 Chat Completions。密钥保存在本机 Windows 凭据管理器中。",
            objectName="muted",
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _roles_card(self):
        card, layout = _card()
        bar = QHBoxLayout()
        bar.setSpacing(16)
        self.hint = QLabel()
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setWordWrap(True)
        bar.addWidget(self.hint, 1)
        self.role_toggle = _button("为不同角色指定模型  ›", self._toggle_roles, "link")
        self.role_toggle.setCheckable(True)
        bar.addWidget(self.role_toggle)
        layout.addLayout(bar)
        self.role_details = QWidget()
        details = QVBoxLayout(self.role_details)
        details.setContentsMargins(0, 0, 0, 0)
        details.setSpacing(12)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 3)
        grid.setColumnStretch(2, 2)
        for row, (role, (title, description)) in enumerate(ROLE_INFO.items()):
            box = _Picker()
            box.setAccessibleName(title)
            box.currentTextChanged.connect(self._changed)
            self.roles[role] = box
            grid.addWidget(QLabel(title), row, 0)
            hint = QLabel(description, objectName="muted")
            hint.setWordWrap(True)
            grid.addWidget(hint, row, 1)
            grid.addWidget(box, row, 2)
        details.addLayout(grid)
        foot = QHBoxLayout()
        self.role_note = QLabel(objectName="muted")
        self.role_note.setWordWrap(True)
        foot.addWidget(self.role_note, 1)
        self.share_button = _button("全部使用当前模型", self._share, "link")
        foot.addWidget(self.share_button)
        details.addLayout(foot)
        layout.addWidget(self.role_details)
        return card

    def _toggle_roles(self, expanded):
        self.role_toggle.setChecked(expanded)
        self.role_toggle.setText("收起角色设置" if expanded else "为不同角色指定模型  ›")
        self.role_details.setVisible(expanded)

    def _load(self):
        try:
            config = read_config()
        except (ValueError, OSError, TypeError, KeyError) as exc:
            self.status.setText(f"请检查 {CONFIG_PATH.name} 后重新读取。{exc}")
            self.status.setToolTip(str(CONFIG_PATH))
            self.status.setStyleSheet("color: #a9482a;")
            self.profile_card.hide()
            self.roles_card.hide()
            self.retry.show()
            self.check_button.hide()
            self.save_button.hide()
            return
        self.retry.hide()
        self.profile_card.show()
        self.roles_card.show()
        self.check_button.show()
        self.save_button.show()
        self._reset_editor(config, config["agents"]["original"])
        self._toggle_roles(len(set(config["agents"].values())) > 1)

    def _reset_editor(self, config, active):
        self._source = self._baseline = config
        self._draft = deepcopy(config)
        self._tokens.clear()
        self._env_mode = {name for name, p in config["models"].items() if p["key_env"]}
        self._refresh(active)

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
        multiple = self.picker.count() > 1
        for widget in (self.picker, self.remove_button, self.share_button, *self.roles.values()):
            widget.setVisible(multiple)
        self.role_note.setText(
            "正式对照建议共用同一个本地模型。"
            if multiple else "点击上方“新增模型”，即可为角色分别选择模型。"
        )
        self._select(active)

    def _select(self, name):
        self._active = name
        profile = self._draft["models"][name]
        use_env = name in self._env_mode
        saved = bool(profile.get("key_id"))
        self.key_label.setText("密钥环境变量名" if use_env else "API 密钥")
        self.change_mode.setText("直接粘贴" if use_env else "使用环境变量")
        self.change_mode.setVisible(not saved)
        self.clear_key.setVisible(saved)
        self.env_field.setVisible(use_env)
        with QSignalBlocker(self.env_field):
            self.env_field.setText(profile["key_env"])
        self.fields["api_key"].setVisible(not use_env)
        self.fields["api_key"].setPlaceholderText(
            "已保存，留空沿用或粘贴新密钥替换" if saved else "直接粘贴 API 密钥，本机免密可留空"
        )
        for key, field in self.fields.items():
            with QSignalBlocker(field):
                field.setText(self._tokens.get(name, "") if key == "api_key" else profile[key])
                field.setCursorPosition(0)
        self._changed()

    def _forget_key(self):
        self._draft["models"][self._active].pop("key_id", None)
        self._tokens.pop(self._active, None)
        self._select(self._active)
        self.status.setText("保存配置后将清除该密钥")

    def _toggle_mode(self):
        # 密码与变量名使用不同的输入框，切换时不能把密钥显示为明文。
        if self._active in self._env_mode:
            self._env_mode.remove(self._active)
            self._draft["models"][self._active]["key_env"] = ""
        else:
            self._tokens.pop(self._active, None)
            self._env_mode.add(self._active)
        self._select(self._active)
        (self.env_field if self._active in self._env_mode else self.fields["api_key"]).setFocus()

    def _changed(self):
        profile = self._draft["models"][self._active]
        profile.update({k: self.fields[k].text() for k in ("base_url", "model")})
        profile["key_env"] = self.env_field.text() if self._active in self._env_mode else ""
        token = self.fields["api_key"].text()
        if token and self._active not in self._env_mode:
            self._tokens[self._active] = token
        else:
            self._tokens.pop(self._active, None)
        self._draft["agents"] = {k: w.currentText() for k, w in self.roles.items()}
        selected = set(self._draft["agents"].values())
        shared = selected == {self._active}
        if self._active not in selected:
            self.hint.setText("当前模型尚未分配给角色，检查连接时会跳过它。")
        elif shared:
            self.hint.setText("所有角色共用一个模型，各自独立作答。")
        else:
            self.hint.setText(f"各角色使用了 {len(selected)} 份配置，比较结果时请留意模型差异。")
        self.hint.setStyleSheet("color: #127161;" if shared else "color: #a05b13;")
        self.status.setToolTip(str(CONFIG_PATH))
        if self.is_dirty():
            self.status.setText("有未保存的更改")
            self.status.setStyleSheet("color: #a05b13;")
        else:
            self.status.setText("保存不会调用模型。检查连接前会请你确认。")
            self.status.setStyleSheet("")

    def is_dirty(self):
        return self._baseline is not None and (bool(self._tokens) or self._draft != self._baseline)

    def _add(self):
        name, ok = QInputDialog.getText(self, "新增模型", "为这份配置起个名字（如 local2）")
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
        models[name] = default_profile()
        self._refresh(name)
        self._toggle_roles(True)
        self.fields["model"].setFocus()

    def _remove(self):
        models = self._draft["models"]
        if len(models) <= 1:
            return
        replacement = next(name for name in models if name != self._active)
        answer = QMessageBox.question(
            self,
            "移除配置",
            f"移除 {self._active} 及其已存密钥？使用它的角色将改用 {replacement}。保存配置后生效。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            del models[self._active]
            self._tokens.pop(self._active, None)
            self._env_mode.discard(self._active)
            agents = self._draft["agents"]
            for role, name in agents.items():
                if name == self._active:
                    agents[role] = replacement
            self._refresh(replacement)
            if len(models) == 1:
                self._toggle_roles(False)

    def _share(self):
        for box in self.roles.values():
            box.setCurrentText(self._active)

    def _config(self):
        profiles = {}
        for name, draft in self._draft["models"].items():
            values = {key: text.strip() for key, text in draft.items()}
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
            config = save_editor(
                self._config(), self._tokens, self._source,
                lambda note: QMessageBox.warning(self, "密钥清理提示", note),
            )
        except (ValueError, OSError, TypeError, KeyError) as exc:
            QMessageBox.warning(self, "未保存配置", str(exc))
            return False
        self._reset_editor(config, self._active)
        self.status.setText("已保存至本机。现在可以返回工作台试跑。")
        self.status.setStyleSheet("color: #127161;")
        self.saved.emit()
        return True

    def _check(self):
        if self.save():
            self.checkRequested.emit()
