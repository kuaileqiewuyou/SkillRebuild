"""Conversation-first interface for the built-in ocean exercises."""

from html import escape
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QMainWindow,
    QProgressBar,
    QSizePolicy,
    QWidget,
)

from skillrebuild import ocean_archive
from skillrebuild.ocean_method import NAMES, STAGES, steps
from skillrebuild.paths import ROOT

from .art import icon, logo
from .chat_answers import answer
from .chat_intent import parse
from .chat_widgets import INK, MUTED, STYLE, Composer, centered, glyph_button, txt, wave
from .ocean_ui import clear
from .theme import button, label, row, scroll, vbox

STARTERS = (
    ("tide", "潮位分区", "tides", "#2468df"),
    ("flag", "旗语译码", "flag-code", "#9660ca"),
    ("buoy", "浮标统计", "buoy-data", "#088a82"),
    ("all", "全部运行", "offline", "#596e90"),
)
HELP = (
    "我能运行潮位分区、旗语译码和浮标统计三项本地模拟，也能帮你读实验结果。\n"
    "试试「跑浮标统计，预算 6」「全部跑 3 次」或「第 2 次旗语错在哪」。"
)


def title_for(keys):
    return "三项技能" if len(keys) == 3 else "、".join(NAMES[key] for key in keys)


def params_for(batch):
    return {k: batch[k] for k in ("skills", "trials", "seed", "budget")}


class ChatWindow(QMainWindow):
    def __init__(self, root=ROOT):
        super().__init__()
        self.root = Path(root)
        self.setWindowTitle("SkillRebuild  ·  实验助手")
        self.setWindowIcon(QIcon(logo(64)))
        self.setMinimumSize(660, 510)
        space = self.screen().availableGeometry()
        self.resize(min(1170, space.width() - 44), min(782, space.height() - 56))
        self.setStyleSheet(STYLE)
        self.batch = None
        self.records = []
        self.runner = None
        self.advanced = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.conversation = []
        self.last_focus = (None, None)
        self.rail_preferred = True
        root_widget = QWidget(objectName="chatRoot")
        self.setCentralWidget(root_widget)
        layout = row(0)
        layout.setContentsMargins(0, 0, 0, 0)
        root_widget.setLayout(layout)
        self.rail = self.sidebar()
        layout.addWidget(self.rail)
        body = vbox(None)
        layout.addLayout(body, 1)
        head = row(6)
        head.setContentsMargins(18, 13, 21, 0)
        self.expand = glyph_button("", "rail-toggle", self.toggle_rail, "chatBare")
        self.expand.setAccessibleName("展开侧边栏")
        self.expand.setToolTip("展开侧边栏")
        head.addWidget(self.expand)
        self.compact_new = glyph_button("", "compose", self.new_chat, "chatBare")
        self.compact_new.setToolTip("新对话  Ctrl+N")
        self.compact_new.setAccessibleName("新对话")
        head.addWidget(self.compact_new)
        self.header = txt("Daydreaming", 15, "#3e4e69", 600)
        head.addWidget(self.header)
        head.addStretch()
        head.addWidget(txt("●", 10, "#0ba482"))
        status = txt("本地模拟", 13, MUTED)
        status.setToolTip("只使用三项内置练习。指令由本地规则解析，不调用大模型。")
        head.addWidget(status)
        self.mini_history = glyph_button("", "history", self.show_history, "chatBare")
        self.mini_history.setAccessibleName("最近实验")
        self.mini_history.setToolTip("最近实验")
        head.addWidget(self.mini_history)
        self.mini_advanced = glyph_button("", "panel", lambda: self.detail(), "chatBare")
        self.mini_advanced.setAccessibleName("研究视图")
        self.mini_advanced.setToolTip("研究视图")
        head.addWidget(self.mini_advanced)
        body.addLayout(head)
        self.space_above = QWidget()
        body.addWidget(self.space_above, 9)
        self.greeting = QWidget()
        hero = vbox(self.greeting, 0, 12)
        hero.addWidget(wave())
        self.headline = txt("想做什么实验？", 29, INK, 650)
        self.headline.setAlignment(Qt.AlignCenter)
        hero.addWidget(self.headline)
        hero.addSpacing(6)
        body.addWidget(self.greeting)

        self.feed = QWidget(objectName="chatPaper")
        area = vbox(self.feed)
        self.messages = QWidget()
        self.lines = vbox(self.messages, 0, 18)
        area.addWidget(centered(self.messages, 695, 30))
        area.setContentsMargins(0, 23, 0, 12)
        area.addStretch()
        self.scroller = scroll(self.feed)
        self.scroller.setObjectName("feedScroll")
        self.scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroller.verticalScrollBar().rangeChanged.connect(self.bottom)
        self.scroller.hide()
        body.addWidget(self.scroller, 1)
        self.composer = Composer()
        self.composer.request.connect(self.ask)
        self.composer.stop.connect(self.cancel)
        body.addWidget(centered(self.composer, 734, 19))
        self.suggestions = QWidget()
        choices = row(10)
        choices.setContentsMargins(0, 3, 0, 0)
        self.suggestions.setLayout(choices)
        choices.addStretch()
        self.starters = []
        for key, name, symbol, color in STARTERS:
            prompt = "运行全部三项" if key == "all" else "运行" + name
            btn = glyph_button(name, symbol, lambda _, p=prompt: self.ask(p), "chatChip", color, 17)
            btn.setToolTip("按当前设置" + prompt)
            self.starters.append(btn)
            choices.addWidget(btn)
        choices.addStretch()
        body.addWidget(self.suggestions)
        self.space_below = QWidget()
        body.addWidget(self.space_below, 12)
        self.footer = label("本地规则模拟，仅支持内置实验与结果查询。", "chatHint")
        self.footer.setAlignment(Qt.AlignCenter)
        body.addWidget(self.footer)
        body.addSpacing(13)
        self.new_shortcut = QShortcut("Ctrl+N", self)
        self.new_shortcut.activated.connect(self.new_chat)
        self.focus_shortcut = QShortcut("Ctrl+L", self)
        self.focus_shortcut.activated.connect(self.composer.input.setFocus)
        self.new_chat()
        self.layout_rail()

    def sidebar(self):
        rail = QFrame(objectName="chatRail")
        rail.setFixedWidth(224)
        layout = vbox(rail, 13, 6)
        top = row(8)
        top.setContentsMargins(6, 4, 0, 13)
        mark = label()
        mark.setPixmap(logo(29))
        top.addWidget(mark)
        top.addWidget(txt("SkillRebuild", 18, INK, 650))
        top.addStretch()
        self.collapse = glyph_button("", "rail-toggle", self.toggle_rail, "chatBare")
        self.collapse.setToolTip("收起侧边栏")
        self.collapse.setAccessibleName("收起侧边栏")
        top.addWidget(self.collapse)
        layout.addLayout(top)
        self.fresh = glyph_button("新对话", "compose", self.new_chat, "chatNew", "#304867", 18)
        self.fresh.setToolTip("开启新对话  Ctrl+N")
        layout.addWidget(self.fresh)
        layout.addSpacing(20)
        layout.addWidget(txt("   最近实验", 12, MUTED, 500))
        self.record_body = QWidget(objectName="chatRailBody")
        self.items = vbox(self.record_body, 0, 3)
        history = scroll(self.record_body)
        history.setObjectName("railScroll")
        history.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(history, 1)
        self.study = glyph_button("研究视图", "external", lambda: self.detail(), "chatNav")
        self.study.setToolTip("打开完整工作台，查看图表、逐步回放和实验记录")
        self.info = glyph_button("方法与题库", "book", lambda: self.detail("guide"), "chatNav")
        layout.addWidget(self.info)
        layout.addWidget(self.study)
        return rail

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "mini_history"):
            self.layout_rail()

    def layout_rail(self):
        narrow = self.width() < 866
        opened = self.rail_preferred and not narrow
        self.rail.setVisible(opened)
        self.expand.setVisible(not opened and not narrow)
        self.compact_new.setVisible(not opened)
        self.mini_history.setVisible(not opened)
        self.mini_advanced.setVisible(not opened)

    def toggle_rail(self):
        self.rail_preferred = not self.rail_preferred
        self.layout_rail()

    def refresh(self):
        try:
            self.records = ocean_archive.list_batches(self.root)
        except OSError:
            self.records = []
        clear(self.items)
        self.history_buttons = []
        for data in self.records[:25]:
            name = title_for(data["skills"])
            caption = f"{name}    {data['started'][5:16]}"
            b = button(caption, lambda _, ref=data["id"]: self.restore(ref), "chatHistory")
            b.setStyleSheet("font-size:13px; padding:0 8px;")
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setCheckable(True)
            b.setChecked(bool(self.batch and self.batch["id"] == data["id"]))
            b.setToolTip(f"{data['started']}   {name}   {data['trials']} 次题序   种子 {data['seed']}")
            self.items.addWidget(b)
            self.history_buttons.append(b)
        if not self.records:
            self.items.addWidget(txt("   还没有实验记录", 13, "#8791a3"))
        if len(self.records) > 25:
            self.items.addWidget(button("全部记录", lambda: self.detail("history"), "chatLink"))
        self.items.addStretch()

    def switch_mode(self, empty):
        for piece in (self.greeting, self.space_above, self.space_below, self.suggestions):
            piece.setVisible(empty)
        self.scroller.setVisible(not empty)
        self.placeholder()

    def placeholder(self):
        if self.runner:
            hint = "正在运行本地实验…"
        elif not self.conversation:
            hint = (
                "输入实验要求，例如「把三项都跑一遍」"
                if not self.records
                else "输入实验要求，或问我「上次错在哪？」"
            )
        else:
            hint = "继续提问，或开始另一个实验…"
        self.composer.input.setPlaceholderText(hint)

    def new_chat(self):
        if self.runner:
            return
        clear(self.lines)
        self.conversation = []
        self.batch = None
        self.last_focus = (None, None)
        self.header.setText("Daydreaming")
        self.composer.options.setChecked(False)
        self.composer.input.clear()
        self.composer.reset()
        self.refresh()
        self.switch_mode(True)
        self.composer.input.setFocus()

    def bottom(self):
        bar = self.scroller.verticalScrollBar()
        bar.setValue(bar.maximum())

    def add_user(self, s):
        self.conversation.append(("user", s))
        self.switch_mode(False)
        bubble = label(s, "chatUser")
        bubble.setTextInteractionFlags(Qt.TextSelectableByMouse)
        line = row(0)
        line.addStretch(1)
        line.addWidget(bubble, 0, Qt.AlignRight)
        self.lines.addLayout(line)
        bubble.ensurePolished()
        if bubble.sizeHint().width() > 526:
            bubble.setWordWrap(True)
            bubble.setFixedWidth(526)
        QTimer.singleShot(0, self.bottom)

    def agent_block(self):
        line = row(11)
        avatar = label()
        avatar.setPixmap(logo(26))
        line.addWidget(avatar, 0, Qt.AlignTop)
        parts = vbox(None, 0, 8)
        parts.addSpacing(1)
        line.addLayout(parts, 1)
        self.lines.addLayout(line)
        return parts

    def reply(self, s, actions=(), target=None):
        self.conversation.append(("assistant", s))
        box = target or self.agent_block()
        content = label("", "chatMessage", True)
        content.setTextFormat(Qt.RichText)
        content.setText('<div style="line-height:138%">' + escape(s).replace("\n", "<br>") + "</div>")
        content.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        box.addWidget(content)
        menu = row(3)
        for name, fn in actions:
            menu.addWidget(button(name, fn, "chatLink"))
        copy = glyph_button("", "copy-chat", None, "chatBare", "#8492a5", 16)
        copy.setToolTip("复制回答")
        copy.setAccessibleName("复制回答")

        def transfer():
            QApplication.clipboard().setText(s)
            copy.setIcon(icon("tick", "#098474", 16))
            copy.setToolTip("已复制")

        copy.clicked.connect(transfer)
        menu.addWidget(copy)
        menu.addStretch()
        box.addLayout(menu)
        QTimer.singleShot(0, self.bottom)
        self.composer.input.setFocus()

    def restore(self, ref):
        if self.runner:
            return
        try:
            batch = ocean_archive.load(self.root, ref)
        except (OSError, ValueError, TypeError, KeyError):
            self.refresh()
            self.add_user("查看历史实验")
            self.reply("这条记录暂时无法读取，请检查本地归档。")
            return
        self.new_chat()
        self.add_user(f"查看{title_for(batch['skills'])}的实验结果")
        self.finish_batch(batch)

    def show_history(self):
        self.ask("查看最近的实验")

    def choose_batch(self, recent=False):
        if not recent and self.batch:
            return self.batch
        if not self.records:
            return None
        try:
            return ocean_archive.load(self.root, self.records[0]["id"])
        except (ValueError, OSError):
            return None

    def ask(self, s):
        if self.runner:
            return
        self.composer.options.setChecked(False)
        self.add_user(s)
        req = parse(s)
        kind = req["kind"]
        if kind == "run":
            self.launch(req)
        elif kind == "error":
            self.reply(req["message"])
        elif kind == "history":
            self.refresh()
            if not self.records:
                self.reply("还没有实验记录。可以从「运行潮位分区」开始。")
                return
            text = "\n".join(
                f"{d['started']}    {title_for(d['skills'])}，{d['trials']} 次题序" for d in self.records[:5]
            )
            self.reply(
                text,
                [
                    ("查看最近一次", lambda _, ref=self.records[0]["id"]: self.restore(ref)),
                    ("所有记录", lambda: self.detail("history")),
                ],
            )
        elif kind in ("help", "unknown"):
            self.reply(
                HELP if kind == "help" else "我没识别出具体任务。" + HELP,
                [(name, lambda _, t=name: self.ask("运行" + t)) for _, name, _, _ in STARTERS[:3]],
            )
        elif kind == "guide" and any(
            k in s
            for k in ("论文", "表4", "表 4", "题库", "研究方法", "方法对照", "怎么跑", "如何运行", "怎么运行")
        ):
            self.reply(
                "实验依次记录属性推断、方案选择和文件复核，再封存文件并统一评分。这里用固定的海洋练习模拟，论文表 4 的复算单独展示。",
                [("查看论文对照", lambda: self.detail("guide")), ("论文指标核算", lambda: self.detail("paper"))],
            )
        else:
            recent = "上次" in s or "最近" in s
            batch = self.choose_batch(recent)
            if batch is not None and batch is not self.batch:
                self.focus_batch(batch)
            self.respond(batch, req)

    def respond(self, batch, req):
        kind = req["kind"]
        skill = req.get("skill")
        trial = req.get("trial")
        if "skill" not in req:
            skill = self.last_focus[0]
            if "trial" not in req:
                trial = self.last_focus[1]
        matches = [
            i
            for i, r in enumerate((batch or {}).get("runs", []))
            if skill in (None, "all", r["skill"]) and trial in (None, r["trial"])
        ]
        message = answer(batch, kind, skill, trial)
        if not matches:
            self.reply(message)
            return
        index = matches[0]
        self.last_focus = (skill, trial)
        actions = []
        if kind == "process":
            actions.append(("逐步回放", lambda: self.detail("replay", batch, index)))
        if kind == "files":
            actions.append(("打开文件夹", lambda: self.folder(batch)))
            actions.append(("查看文件内容", lambda: self.detail("files", batch, index)))
        if kind == "guide":
            actions.append(("对照论文", lambda: self.detail("paper")))
        actions.append(("详细分析", lambda: self.detail("analyse", batch, index)))
        self.reply(message, actions)

    def launch(self, req):
        previous = self.choose_batch()
        if req.get("repeat") and previous is None and "skill" not in req:
            self.reply("还没有可重复的实验。请先选择潮位分区、旗语译码或浮标统计。")
            return
        opts = self.composer.values()
        if req.get("repeat") and previous:
            opts.update(params_for(previous))
        elif self.batch:
            opts["skills"] = self.batch["skills"]
        if req.get("skill"):
            opts["skills"] = list(NAMES) if req["skill"] == "all" else [req["skill"]]
        opts.update({k: req[k] for k in ("trials", "budget", "seed") if k in req})
        if "skills" not in opts:
            self.reply(
                "想先跑哪一项？", [(name, lambda _, s=key: self.quick(s, opts)) for key, name, _, _ in STARTERS]
            )
            return
        self.params = opts
        self.runner = steps(**opts)
        self.run_count = len(opts["skills"]) * opts["trials"]
        self.step_count = 0
        self.pending = self.agent_block()
        self.progress_panel = QFrame(objectName="chatProgress")
        box = vbox(self.progress_panel, 13, 7)
        bar = row()
        self.progress_label = txt("正在准备", 14, INK, 600)
        bar.addWidget(self.progress_label)
        bar.addStretch()
        self.skip = button("直接完成", self.fast, "chatLink")
        bar.addWidget(self.skip)
        box.addLayout(bar)
        self.progress = QProgressBar(objectName="chatLine")
        self.progress.setTextVisible(False)
        self.progress.setRange(0, self.run_count * (max(1, opts["budget"] * 2 // 3) + 6))
        box.addWidget(self.progress)
        self.note = label("", "muted", True)
        box.addWidget(self.note)
        self.pending.addWidget(self.progress_panel)
        self.set_busy(True)
        self.timer.start(max(38, 155 // self.run_count))
        self.step()
        QTimer.singleShot(0, self.bottom)

    def quick(self, key, opts):
        self.ask(
            f"运行{NAMES.get(key, '全部三项')}，预算 {opts['budget']}，种子 {opts['seed']}，重复 {opts['trials']} 次"
        )

    def set_busy(self, running):
        self.composer.set_busy(running)
        self.fresh.setEnabled(not running)
        self.compact_new.setEnabled(not running)
        self.record_body.setEnabled(not running)
        self.placeholder()

    def step(self):
        if not self.runner:
            return
        try:
            index, event = next(self.runner)
        except StopIteration as done:
            self.release()
            batch = done.value
            saved = True
            try:
                ocean_archive.save(self.root, batch)
            except (ValueError, OSError):
                saved = False
            self.finish_batch(batch, self.pending, saved)
            return
        except (KeyError, ValueError, OSError, TypeError) as exc:
            self.release()
            self.reply(f"这次实验没有完成。{exc}", target=self.pending)
            return
        self.step_count += 1
        skill = self.params["skills"][index // self.params["trials"]]
        self.progress_label.setText(
            f"{NAMES[skill]}   ·   {STAGES[event['stage']]}    {index + 1}/{self.run_count}"
        )
        self.progress.setValue(self.step_count)
        self.note.setText(event["title"] + f"    ·    本次已使用 {event['calls']} 份开发答卷")

    def fast(self):
        self.timer.stop()
        while self.runner:
            self.step()

    def release(self):
        self.timer.stop()
        self.runner = None
        self.progress_panel.hide()
        self.progress_panel.deleteLater()
        self.set_busy(False)

    def cancel(self):
        if self.runner:
            self.runner.close()
            self.release()
            self.reply("已停止。本次未完成的结果没有写入实验记录。", target=self.pending)

    def focus_batch(self, batch):
        self.batch = batch
        self.last_focus = (None, None)
        self.header.setText(title_for(batch["skills"]) + "   ·   " + batch["started"][5:16])
        self.refresh()

    def finish_batch(self, batch, box=None, saved=True):
        self.focus_batch(batch)
        content = answer(batch, "summary")
        if not saved:
            content += "\n保存失败，结果仅在当前窗口可用。请检查目录写入权限。"

        def follow(text):
            if self.runner:
                return
            self.focus_batch(batch)
            self.ask(text)

        actions = [
            ("看错题", lambda: follow("错在哪？")),
            ("实验过程", lambda: follow("看看实验过程")),
            ("详细分析", lambda: self.detail("analyse", batch, 0)),
        ]
        if saved:
            actions.append(("报告与文件", lambda: self.folder(batch)))
        self.reply(content, actions, box)

    def folder(self, batch):
        path = self.root / "复现实验" / batch["id"]
        if not path.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.reply("未能打开目录。请从研究视图的实验记录查看这次实验。")

    def detail(self, page="home", batch=None, index=0):
        from .ocean_window import ResearchWindow

        if self.advanced is None:
            self.advanced = ResearchWindow(self.root)
        window = self.advanced
        if not window.board.process:
            window.refresh()
            if page in ("guide", "paper"):
                window.guide.select(2 if page == "paper" else 0)
                window.switch(1)
            elif page in ("analyse", "replay", "files") and batch:
                window.show_batch(batch, "analyse" if page == "analyse" else "replay", index)
                if page == "files":
                    window.board.jump(4)
                    window.board.display_tab(2)
            else:
                window.switch(5 if page == "history" else 0)
        window.showNormal()
        window.raise_()
        window.activateWindow()

    def changeEvent(self, event):
        super().changeEvent(event)
        if (
            event.type() == event.Type.ActivationChange
            and self.isActiveWindow()
            and self.advanced
            and not self.runner
        ):
            self.refresh()

    def closeEvent(self, event):
        if self.advanced and self.advanced.isVisible() and not self.advanced.close():
            event.ignore()
            return
        self.timer.stop()
        if self.runner:
            self.runner.close()
        event.accept()
