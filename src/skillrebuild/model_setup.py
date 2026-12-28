"""Windows 模型配置窗口，仅在用户手动启动时读写本地设置。"""

import re
import tkinter as tk
from copy import deepcopy
from tkinter import messagebox, simpledialog, ttk

from .model_config import CONFIG_PATH, read_config, save_config, validate_config


ROLES = {"original": "原始技能", "plain": "无技能", "basic": "逐轮更新", "review": "历史复查"}
FIELDS = ("base_url", "model", "key_env", "temperature", "max_tokens", "timeout")
DEFAULT = dict(zip(FIELDS, ("http://127.0.0.1:11434/v1", "", "", 0, 512, 90)))
BG, INK, MUTED, BLUE = "#f3f6fa", "#182c40", "#475f75", "#165aba"
FONT = ("Microsoft YaHei UI", -14)


def typed_profile(name, draft):
    values = {key: str(draft.get(key, DEFAULT[key])).strip() for key in FIELDS}
    env = values["key_env"]
    if env and not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,79}", env):
        raise ValueError(f"配置 {name} 的密钥栏只允许填写不超过 80 位的环境变量名，例如 LAB_API_KEY。请勿填写密钥本身。")
    try:
        values["temperature"] = float(values["temperature"])
        values["max_tokens"] = int(values["max_tokens"])
        values["timeout"] = float(values["timeout"])
    except ValueError:
        raise ValueError(f"请检查配置 {name} 的推理参数。输出上限应为整数，温度与超时时间应为数值。") from None
    return {**draft, **values}


def label(parent, text, color=INK, size=14, weight="normal"):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w",
                    font=(FONT[0], -size, weight), justify="left", padx=0, pady=0)


def button(parent, text, command, primary=False):
    return tk.Button(parent, text=text, command=command, font=FONT, cursor="hand2",
                     bg=BLUE if primary else "#e9eff7", fg="white" if primary else INK,
                     relief="flat", bd=0, padx=13, pady=5)


class ModelSetup:
    def __init__(self, root, config):
        self.root = root
        self.config = deepcopy(config)
        self.models = self.config["models"]
        self.active = next(iter(self.models))
        self.dirty = False
        self.loading = False
        self.selected = tk.StringVar(root, value=self.active)
        self.fields = {key: tk.StringVar(root) for key in FIELDS}
        self.roles = {role: tk.StringVar(root, value=config["agents"][role]) for role in ROLES}
        root.title("SkillRebuild  ·  模型配置")
        root.geometry(f"660x{min(826, max(420, root.winfo_screenheight() - 120))}")
        root.minsize(548, 370)
        root.configure(bg=BG)
        root.option_add("*Font", FONT)
        root.option_add("*TCombobox*Listbox.font", FONT)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-s>", lambda _: self.save())
        style = ttk.Style(root)
        style.configure("TCombobox", padding=4)
        style.configure("TEntry", padding=5)
        footer = tk.Frame(root, bg="white", padx=22, pady=12)
        footer.pack(fill="x", side="bottom")
        button(footer, "保存配置", self.save, True).pack(side="right")
        self.status = label(footer, "仅保存本地配置，不发送模型请求。", MUTED, 13)
        self.status.pack(side="left")

        canvas = tk.Canvas(root, bg=BG, highlightthickness=0, yscrollincrement=24)
        scroll = ttk.Scrollbar(root, orient="vertical", command=canvas.yview)
        scroll.pack(side="right", fill="y")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(fill="both", expand=True)
        body = tk.Frame(canvas, bg=BG, padx=20, pady=14)
        slot = canvas.create_window(0, 0, window=body, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(slot, width=e.width))
        body.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        root.bind("<MouseWheel>", lambda e: canvas.yview_scroll(-int(e.delta / 120), "units"))
        label(body, "模型与角色", size=23, weight="bold").pack(fill="x")
        label(body, "使用兼容 OpenAI Chat Completions 的模型服务。", MUTED).pack(fill="x", pady=(3, 13))

        form = tk.Frame(body, bg="white", padx=18, pady=15)
        form.pack(fill="x")
        bar = tk.Frame(form, bg="white")
        bar.pack(fill="x", pady=(0, 6))
        label(bar, "模型配置", weight="bold", size=16).pack(side="left", padx=(0, 15))
        self.remove_button = button(bar, "删除", self.remove)
        self.remove_button.pack(side="right")
        button(bar, "新增", self.add).pack(side="right", padx=8)
        self.picker = self.combo(bar, self.selected)
        self.picker.pack(side="left", fill="x", expand=True)
        self.picker.bind("<<ComboboxSelected>>", lambda _: self.switch(self.selected.get()))
        for key, title in (("base_url", "接口根地址  Base URL"), ("model", "模型名称  Model ID"),
                           ("key_env", "密钥环境变量名  ·  本地服务无需密钥时可留空")):
            label(form, title).pack(fill="x", pady=(8, 3))
            ttk.Entry(form, textvariable=self.fields[key], font=FONT).pack(fill="x")
            if key == "base_url":
                label(form, "通常以 /v1 结尾，无需填写 /chat/completions。", MUTED, 13).pack(fill="x", pady=(3, 0))
        label(form, "例如 LAB_API_KEY。请勿将实际密钥粘贴到配置中。", MUTED, 13).pack(fill="x", pady=(3, 0))
        params = tk.Frame(form, bg="white")
        params.pack(fill="x", pady=(12, 0))
        for i, (key, title) in enumerate(zip(FIELDS[3:], ("温度", "输出上限（Token）", "超时（秒）"))):
            params.columnconfigure(i, weight=1, uniform="params")
            pad = (0 if not i else 6, 0 if i == 2 else 6)
            label(params, title, size=13).grid(row=0, column=i, sticky="ew", padx=pad, pady=(0, 4))
            ttk.Entry(params, font=FONT, width=8, textvariable=self.fields[key]).grid(
                row=1, column=i, sticky="ew", padx=pad)

        roles = tk.Frame(body, bg="white", padx=18, pady=15)
        roles.pack(fill="x", pady=(12, 0))
        for i in range(2):
            roles.columnconfigure(i, weight=1, uniform="roles")
        label(roles, "角色分配", weight="bold", size=16).grid(row=0, column=0, sticky="w")
        button(roles, "全部使用当前配置", self.share).grid(row=0, column=1, sticky="e")
        self.bindings = {}
        for i, (role, name) in enumerate(ROLES.items()):
            col, row = i % 2, 1 + (i // 2) * 2
            pad = (8, 0) if col else (0, 8)
            label(roles, name).grid(row=row, column=col, sticky="ew", padx=pad, pady=(6, 3))
            box = self.combo(roles, self.roles[role])
            box.grid(row=row + 1, column=col, sticky="ew", padx=pad)
            self.bindings[role] = box
        self.hint = label(roles, "", MUTED, 13)
        self.hint.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        for variable in (*self.fields.values(), *self.roles.values()):
            variable.trace_add("write", self.changed)
        self.load(self.active)

    @staticmethod
    def combo(parent, variable):
        box = ttk.Combobox(parent, textvariable=variable, state="readonly", width=12, font=FONT)
        box.bind("<MouseWheel>", lambda _: "break")
        return box

    def changed(self, *_):
        if not self.loading:
            self.dirty = True
            self.status.configure(text="有未保存的更改。", fg="#97550e")
        self.update_hint()

    def update_hint(self):
        if len({v.get() for v in self.roles.values()}) == 1:
            self.hint.configure(text="四个角色共用同一配置，可进行同条件对照。", fg="#127161")
        else:
            self.hint.configure(text="正在混用配置。正式同条件对照建议四个角色共用一个配置。", fg="#97550e")

    def capture(self):
        self.models[self.active].update({k: v.get() for k, v in self.fields.items()})

    def load(self, name):
        self.active = name
        self.selected.set(name)
        self.loading = True
        for k, v in self.fields.items():
            v.set(self.models[name].get(k, DEFAULT[k]))
        self.loading = False
        for box in (self.picker, *self.bindings.values()):
            box.configure(values=list(self.models))
        self.remove_button.configure(state="disabled" if len(self.models) == 1 else "normal")
        self.update_hint()

    def switch(self, name):
        self.capture()
        self.load(name)

    def add(self):
        name = simpledialog.askstring("新增配置", "配置名（例如 local2，使用字母、数字、短横线或下划线）", parent=self.root)
        if name is None:
            return
        name = name.strip()
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,39}", name) or name in self.models:
            messagebox.showerror("配置名不可用", "请使用未重复的配置名，以英文字母开头，最多 40 位，可含数字、短横线和下划线。", parent=self.root)
            return
        self.models[name] = DEFAULT.copy()
        self.switch(name)
        self.changed()

    def remove(self):
        if len(self.models) == 1:
            return
        fallback = next(k for k in self.models if k != self.active)
        if not messagebox.askyesno("删除配置", f"要删除 {self.active} 吗？引用它的角色会改用 {fallback}。",
                                    parent=self.root, default="no"):
            return
        del self.models[self.active]
        for v in self.roles.values():
            if v.get() == self.active:
                v.set(fallback)
        self.load(fallback)
        self.changed()

    def share(self):
        for v in self.roles.values():
            v.set(self.active)

    def save(self):
        self.capture()
        try:
            cfg = deepcopy(self.config)
            for name, profile in self.models.items():
                try:
                    cfg["models"][name] = typed_profile(name, profile)
                except ValueError:
                    self.load(name)
                    raise
            cfg["agents"] = {role: v.get() for role, v in self.roles.items()}
            validate_config(cfg)
            save_config(cfg)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("未保存配置", str(exc), parent=self.root)
            return False
        self.dirty = False
        self.status.configure(text="已保存。下次运行时生效。", fg="#127161")
        messagebox.showinfo("配置已保存", f"已保存至 {CONFIG_PATH}\n\n"
                            "接下来可双击“检查模型连接.cmd”验证配置，确认后再打开“运行模型实验.cmd”。"
                            "\n\n连接检查与实验会调用模型，使用收费服务时可能产生费用。", parent=self.root)
        return True

    def close(self):
        if self.dirty:
            answer = messagebox.askyesnocancel("尚未保存", "关闭前要保存本次更改吗？", parent=self.root)
            if answer is None or (answer and not self.save()):
                return
        self.root.destroy()


def main():
    root = tk.Tk()
    root.withdraw()
    try:
        app = ModelSetup(root, read_config())
    except (OSError, ValueError, KeyError, TypeError, StopIteration, AttributeError) as exc:
        messagebox.showerror("配置读取失败", f"请检查 {CONFIG_PATH}。\n{exc}")
        root.destroy()
        return 1
    root.deiconify()
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
