"""Compact study configuration. Entering or editing the form makes no inference calls."""

import math
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QSpinBox,
    QWidget,
)

from skillrebuild import model_config, study_local
from skillrebuild.study import ROLES, allocation, schedule
from skillrebuild.study_input import TASK_OPTIONS, load_task
from skillrebuild.study_models import estimate, flash_range, official_flash
from skillrebuild.study_run import LOCAL

from .model_page import ModelPage, _Picker
from .ocean_ui import badge, clear, text
from .theme import button, divider, label, row, vbox


def inputs(lay, items):
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(16)
    grid.setVerticalSpacing(7)
    for i, (title, field) in enumerate(items):
        field.setAccessibleName(title)
        grid.setColumnStretch(i, 1)
        grid.addWidget(label(title, "muted"), 0, i)
        grid.addWidget(field, 1, i)
    lay.addLayout(grid)


class Profiles(ModelPage):
    """Reuse the profile editor without exposing the legacy role mappings."""

    def _load(self):
        super()._load()
        self.roles_card.hide()
        self.check_button.hide()

    def _changed(self):
        super()._changed()
        if not self.is_dirty():
            self.status.setText("保存后可在新建实验中选择模型。")


def combo():
    box = _Picker()
    box.setMinimumWidth(95)
    return box


def spin(low, high, default):
    field = QSpinBox()
    field.setRange(low, high)
    field.setValue(default)
    return field


class Setup(QWidget):
    start = Signal(object)
    model_settings = Signal()

    def __init__(self, root):
        super().__init__()
        self.root = Path(root)
        self.price_fields = {}
        self.profiles = {}
        self.task = None
        self.custom = None
        self.setMaximumWidth(800)
        box = vbox(self, 0, 15)
        heading = row()
        heading.addWidget(text("新建实验", 26, "#15243d", 700))
        heading.addStretch()
        heading.addWidget(badge("Output  ·  仅观察最终答复"))
        box.addLayout(heading)
        header = row(8)
        header.addWidget(label("目标技能", "section"))
        header.addStretch()
        self.peek = button("查看技能与样例", self.preview, "link")
        header.addWidget(self.peek)
        box.addLayout(header)
        source = row(10)
        self.selector = combo()
        self.selector.setAccessibleName("目标技能")
        for key, name in TASK_OPTIONS.items():
            self.selector.addItem(
                name + ("   ·   多步骤评测" if key == "fulfillment" else "   ·   字段评测"), key
            )
        source.addWidget(self.selector, 1)
        self.choose = button("  选择文件夹", self.choose_folder, "", "folder")
        self.choose.setToolTip("导入自有 SKILL.md 和 benchmark.json，支持 references/规则.md。")
        source.addWidget(self.choose)
        box.addLayout(source)
        self.about = label("", "muted", True)
        box.addWidget(self.about)
        box.addWidget(divider())
        model_head = row(10)
        model_head.addWidget(label("模型配置", "section"))
        model_head.addStretch()
        model_head.addWidget(button("管理模型", lambda: self.model_settings.emit(), "link"))
        box.addLayout(model_head)
        self.models = {r: combo() for r in ROLES}
        inputs(box, [(ROLES[r], c) for r, c in self.models.items()])
        self.model_note = label("", "muted", True)
        box.addWidget(self.model_note)
        box.addWidget(divider())
        heading = row(8)
        heading.addWidget(label("实验参数", "section"))
        heading.addStretch()
        self.quick = button("快速试跑", lambda: self.preset(8, 1), "tab")
        self.formal = button("完整实验", lambda: self.preset(96, 3), "tab")
        for b in (self.quick, self.formal):
            b.setCheckable(True)
            heading.addWidget(b)
        box.addLayout(heading)
        self.budget = spin(6, 96, 8)
        self.budget.setSuffix(" 次")
        self.repeats = spin(1, 5, 1)
        self.repeats.setSuffix(" 次")
        self.eval_repeats = spin(1, 7, 1)
        self.eval_repeats.setSuffix(" 次")
        self.repeats.setToolTip("每次从头生成技能，开发题顺序随种子变化。")
        self.eval_repeats.setToolTip("同一份技能、同一道留出题，重新执行并作答。")
        inputs(
            box, [("每次目标调用预算", self.budget), ("独立重建", self.repeats), ("每题评测", self.eval_repeats)]
        )
        self.scope = label("", "muted", True)
        box.addWidget(self.scope)
        self.more = button("高级设置  ›", None, "link")
        self.more.setCheckable(True)
        box.addWidget(self.more, 0, Qt.AlignLeft)
        self.extra = QFrame()
        extra = vbox(self.extra, 0, 9)
        seed = row()
        seed.addWidget(label("起始种子", "muted"))
        self.seed = spin(0, 999999, 42)
        self.seed.setFixedWidth(148)
        seed.addWidget(self.seed)
        seed.addWidget(label("每次种子加一，留出题保持不变。", "muted", True), 1)
        extra.addLayout(seed)
        self.pricing = vbox(None, 0, 6)
        extra.addLayout(self.pricing)
        box.addWidget(self.extra)
        self.extra.hide()
        self.more.toggled.connect(self.toggle)
        box.addWidget(divider())
        footer = row(12)
        copy = vbox(None, 0, 5)
        self.requests = text("", 15, "#22395c", 650)
        self.quote = label("", "muted", True)
        copy.addWidget(self.requests)
        copy.addWidget(self.quote)
        footer.addLayout(copy, 1)
        self.run = button("  开始实验", self.launch, "primary", "start")
        self.run.setMinimumSize(148, 43)
        footer.addWidget(self.run)
        box.addLayout(footer)
        box.addStretch()
        self.budget.valueChanged.connect(self.summary)
        self.repeats.valueChanged.connect(self.summary)
        self.eval_repeats.valueChanged.connect(self.summary)
        self.selector.currentIndexChanged.connect(self.select)
        for c in self.models.values():
            c.currentIndexChanged.connect(self.update_prices)
        self.refresh()
        self.select()

    def toggle(self, opened):
        self.more.setText("收起设置" if opened else "高级设置  ›")
        self.extra.setVisible(opened)

    def preset(self, cap, repeat):
        self.budget.setValue(cap)
        self.repeats.setValue(repeat)
        self.eval_repeats.setValue(repeat if self.task and self.task.key == "fulfillment" else 1)
        self.summary()

    def refresh(self):
        preferred = None
        try:
            config = model_config.read_config()
            self.profiles = config["models"]
            # Reuse an existing shared Flash binding. Never send requests on startup.
            previous = set(config.get("agents", {}).values())
            if len(previous) == 1:
                name = next(iter(previous))
                if official_flash(self.profiles.get(name, {})):
                    preferred = name
        except (ValueError, OSError, KeyError, TypeError):
            self.profiles = {}
        for c in self.models.values():
            key = c.currentData() or preferred
            c.blockSignals(True)
            c.clear()
            if study_local.available(self.root):
                c.addItem("Qwen2.5 1.5B · 本机", LOCAL)
            for name, p in self.profiles.items():
                if p.get("model"):
                    c.addItem(f"{p['model']}  ·  {name}", name)
            if c.count() == 0:
                c.addItem("请先配置模型", None)
            c.setCurrentIndex(max(0, c.findData(key)) if key else 0)
            c.blockSignals(False)
        self.update_prices()

    def select(self):
        key = self.selector.currentData()
        try:
            self.task = self.custom if key == "custom" else load_task(key)
        except (OSError, ValueError) as exc:
            self.task = None
            self.about.setText(str(exc))
        if self.task:
            t = self.task
            self.budget.setMaximum(min(96, t.dev_count))
            self.eval_repeats.setEnabled(t.key == "fulfillment")
            if t.key != "fulfillment":
                self.eval_repeats.setValue(1)
            elif self.formal.isChecked():
                self.eval_repeats.setValue(3)
            self.about.setText(f"{t.brief.split('。')[0]}。  {t.dev_count} 道开发题  ·  {t.test_count} 道留出题")
            self.selector.setToolTip(str(t.folder))
        self.peek.setEnabled(bool(self.task))
        self.summary()

    def choose_folder(self):
        chosen = QFileDialog.getExistingDirectory(self, "选择自建 Skill 目录", str(self.root))
        if chosen:
            try:
                self.import_task(Path(chosen))
            except (ValueError, OSError) as exc:
                QMessageBox.warning(
                    self,
                    "技能未导入",
                    f"{exc}\n\n自建任务需要 SKILL.md 和 benchmark.json。仅替换内置任务的说明时，先选择对应的题库。",
                )

    def import_task(self, folder):
        if (folder / "benchmark.json").exists():
            task = load_task("custom", folder)
        else:
            key = self.selector.currentData()
            if key == "custom":
                raise ValueError("请选择题库或提供 benchmark.json。")
            if (
                QMessageBox.question(
                    self,
                    "沿用题库",
                    f"该目录没有 benchmark.json。确定使用「{TASK_OPTIONS[key]}」的题面与评分规则吗？",
                )
                != QMessageBox.Yes
            ):
                return
            task = load_task(key, folder)
        self.custom = task
        idx = self.selector.findData("custom")
        if idx < 0:
            self.selector.addItem("", "custom")
            idx = self.selector.count() - 1
        self.selector.setItemText(idx, task.title + "   /   " + folder.name)
        self.selector.setCurrentIndex(idx)
        self.select()

    def preview(self):
        task = self.task
        win = QDialog(self)
        win.setWindowTitle(task.title + " · 任务材料")
        win.resize(680, 565)
        lay = vbox(win, 22, 12)
        lay.addWidget(label("目标模型可见原始技能。重建模型只接收公开题面与开发答复。", "muted", True))
        editor = QPlainTextEdit()
        editor.setReadOnly(True)
        data = "公开题面\n" + task.brief
        if task.key == "fulfillment":
            from skillrebuild.fulfillment import ACTION_BRIEF

            data += "\n\n评测时的操作要求\n" + ACTION_BRIEF
        data += "\n\n开发样例\n" + task.dev(self.seed.value())[0]
        for name, content in task.files.items():
            data += "\n\n" + name + "\n" + content
        editor.setPlainText(data)
        lay.addWidget(editor, 1)
        lay.addWidget(button("关闭", win.accept), 0, Qt.AlignRight)
        win.exec()

    def bindings(self):
        return {r: c.currentData() for r, c in self.models.items()}

    def update_prices(self):
        old = {key: [i.text() for i in fields] for key, fields in self.price_fields.items()}
        clear(self.pricing)
        self.price_fields = {}
        names = dict.fromkeys(self.bindings().values())
        for name in names:
            if name in (LOCAL, None):
                continue
            fields = []
            line = row(10)
            line.addWidget(label(f"{name} · 美元 / 百万 Token", "muted", True), 1)
            for val, hint in zip(old.get(name, ("", "")), ("输入单价", "输出单价")):
                field = QLineEdit(val)
                field.setPlaceholderText(hint)
                field.setMaximumWidth(112)
                field.textChanged.connect(self.summary)
                fields.append(field)
                line.addWidget(field)
            self.price_fields[name] = fields
            self.pricing.addLayout(line)
        if self.price_fields:
            self.pricing.addWidget(
                label("估算按每次输入 900、输出 150 Token 计算。结算以服务商为准。", "small", True)
            )
        self.summary()

    def rates(self):
        prices = {LOCAL: {"input": 0, "output": 0}}
        for name, fields in self.price_fields.items():
            vals = [f.text().strip() for f in fields]
            if not any(vals):
                continue
            try:
                values = list(map(float, vals))
                if any(x < 0 or not math.isfinite(x) for x in values):
                    raise ValueError()
            except ValueError:
                raise ValueError("请成对填写非负的输入和输出单价。") from None
            prices[name] = dict(zip(("input", "output"), values))
        return prices

    def summary(self):
        bindings = self.bindings()
        self.run.setEnabled(bool(self.task) and None not in bindings.values())
        if not self.task:
            self.requests.setText("请先选择技能和模型")
            self.scope.clear()
            self.quote.clear()
            self.model_note.setText("请在「管理模型」中添加可用的模型接口。")
            return
        b, t = self.budget.value(), self.repeats.value()
        multi = self.task.key == "fulfillment"
        e = self.eval_repeats.value() if multi else 1
        self.quick.setChecked(b == min(8, self.task.dev_count) and t == 1 and e == 1)
        self.formal.setChecked(b == min(96, self.task.dev_count) and t == 3 and e == (3 if multi else 1))
        counts = schedule(b, t, self.task.test_count, self.task.key, e)
        if multi:
            a = allocation(b)
            self.scope.setText(
                f"属性推断 {a['infer']} 次  ·  方案选择 {a['select']} 次  ·  逐文件验证 {sum(a['refine'])} 次      每组 {self.task.test_count} 题 × {e} 次评测 × {t} 次重建"
            )
        else:
            self.scope.setText("按最终答卷字段判分，保留旧版指标。每组每题评测一次。")
        self.requests.setText(f"预计 {sum(counts.values())} 次模型请求")
        detail = f"目标 {counts['target']}   ·   重建 {counts['builder']}   ·   评测 {counts['evaluator']}"
        if None in bindings.values():
            self.model_note.setText("请在「管理模型」中添加可用的模型接口。")
            self.quote.setText(detail)
            return
        self.model_note.setText(
            "三组使用同一评测模型。每题先执行拣货与运输操作，再核对最终交付单。"
            if multi
            else "三组均由同一评测模型作答，程序按独立答案逐项判分。"
        )
        if set(bindings.values()) == {LOCAL}:
            price = "本机运行，无接口费用"
        else:
            try:
                bill = estimate(
                    bindings,
                    self.rates(),
                    [
                        {"role": k, "prompt_tokens": 900 * n, "completion_tokens": 150 * n}
                        for k, n in counts.items()
                    ],
                )
                if bill is None and all(official_flash(self.profiles.get(v, {})) for v in bindings.values()):
                    n = sum(counts.values())
                    low, high = flash_range(
                        [{"prompt_tokens": 900 * n, "completion_tokens": 150 * n, "prompt_cache_hit_tokens": 0}]
                    )
                    price = f"预估 ¥{low:.2f}–{high:.2f}（未计缓存）"
                else:
                    price = f"约 ${bill:.4f}" if bill is not None else "费用未知，可填写单价"
            except ValueError as exc:
                price = str(exc)
        self.quote.setText(detail + "   ·   " + price)

    def launch(self):
        try:
            prices = self.rates()
        except ValueError as exc:
            QMessageBox.warning(self, "请检查单价", str(exc))
            return
        bindings = self.bindings()
        if None in bindings.values() or not self.task:
            return
        secrets = {}
        names = [n for n in dict.fromkeys(bindings.values()) if n != LOCAL]
        if names:
            sites = "\n".join(
                ROLES[r]
                + "  ·  "
                + str(urlsplit(self.profiles[n]["base_url"]).hostname)
                + "  /  "
                + self.profiles[n]["model"]
                for r, n in bindings.items()
                if n != LOCAL
            )
            detail = (
                f"任务  {self.task.title}\n{sites}\n\n{self.requests.text()}\n{self.quote.text()}\n\n"
                "目标与评测服务会收到原始技能文本。重建服务会收到开发题及答复。评测服务会收到留出题和生成的文件。"
                "评测含操作时还会发送模拟库存流水。外部服务可能收费。确认使用以上服务运行？"
            )
            dialog = QMessageBox(self)
            dialog.setWindowTitle("确认模型请求")
            dialog.setTextFormat(Qt.PlainText)
            dialog.setText(detail)
            dialog.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            dialog.setDefaultButton(QMessageBox.No)
            if dialog.exec() != QMessageBox.Yes:
                return
        for name in names:
            slot = model_config.key_slot(name, self.profiles[name])
            if slot.startswith("@"):
                key, yes = QInputDialog.getText(
                    self, "临时密钥", f"{name} 的 API 密钥，仅本次使用", QLineEdit.Password
                )
                if not yes or not key.strip():
                    return
                secrets[slot] = key.strip()
        self.start.emit(
            {
                "task": self.task,
                "profiles": {n: self.profiles[n] for n in names},
                "bindings": bindings,
                "secrets": secrets,
                "prices": {k: v for k, v in prices.items() if k != LOCAL},
                "seed": self.seed.value(),
                "budget": self.budget.value(),
                "repeats": self.repeats.value(),
                "eval_repeats": self.eval_repeats.value() if self.task.key == "fulfillment" else 1,
            }
        )
