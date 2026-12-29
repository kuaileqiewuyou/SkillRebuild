"""课堂角色使用独立的推理会话，答案和学习笔记分别按两种协议解析。"""

import json
import os
import re
from dataclasses import dataclass

import httpx
from langchain_core.runnables import RunnableLambda

from .agents.notes import WRITING, Draft
from .classroom_bank import SKILLS
from . import credentials
from .model_config import CLIENT_TIMEOUT_SECONDS, ROLES, check_token, key_slot, profiles
from .toy_rubrics import choices, question_text

INSTRUCTION = (
    "请根据题面与本轮说明独立完成虚构的海洋课堂练习。"
    "有选项时回答选项编号，从 1 开始。浮标统计题直接填写所求数值。"
    "只返回由整数构成的 JSON 数组，按题目顺序排列，不要解释，不要输出选项文字。"
    "例如两题返回 [1,2]，单题返回 [1]。"
)


class ModelError(RuntimeError):
    pass


def make_sheet(skill, questions, card):
    """只允许程序内置的三套练习。没有自由文本用户输入和工具接口。"""
    bank = SKILLS[skill]
    if not questions or any(q not in bank["dev"] and q not in bank.get("pilot", ())
                            and q not in bank["test"] for q in questions):
        raise ValueError("只支持内置海洋题。")
    lines = [bank["title"], card or "无额外说明。"]
    options = [choices(skill, q) for q in questions]
    if skill == "buoy":
        lines.append("数值填空题。每题直接填写一个 1 至 99 的整数。")
        lines.extend(f"第{i}题  {question_text(skill, q)}" for i, q in enumerate(questions, 1))
        lines.append(f"请依次返回 {len(questions)} 个统计值组成的 JSON 数组。")
        return "\n".join(lines), options

    def menu(opts):
        return "  ".join(f"{i}.{item}" for i, item in enumerate(opts, 1))

    common = all(opts == options[0] for opts in options)
    if common:
        lines.append("本组共用选项\n" + menu(options[0]))
    for i, (q, opts) in enumerate(zip(questions, options), 1):
        lines.append(f"第{i}题  " + question_text(skill, q))
        if not common:
            lines.append(menu(opts))
    lines.append(f"请依次返回 {len(questions)} 个选项编号组成的 JSON 数组。")
    return "\n".join(lines), options


def parse_answers(text, sizes):
    """缺项、错序风险和越界均显式处理，不把解析失败改成默认答案。"""
    if not isinstance(text, str):
        return [None] * len(sizes)
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text, flags=re.IGNORECASE)
    try:
        ids = json.loads(text)
    except (ValueError, RecursionError):
        return [None] * len(sizes)
    if type(ids) is int and len(sizes) == 1:
        ids = [ids]
    if not isinstance(ids, list) or len(ids) != len(sizes):
        return [None] * len(sizes)
    return [v if type(v) is int and 1 <= v <= n else None for v, n in zip(ids, sizes)]


@dataclass(frozen=True)
class Reply:
    ids: list
    usage: dict
    returned_model: str
    draft: Draft | None = None


def token_counts(usage):
    def count(k):
        n = usage.get(k) if isinstance(usage, dict) else None
        return n if type(n) is int and n >= 0 else None

    a, b, total = [count(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")]
    if total is None and None not in (a, b):
        total = a + b
    return dict(prompt_tokens=a, completion_tokens=b, total_tokens=total)


class Classroom:
    def __init__(self, config, secrets=None, transport=None):
        self.profiles = profiles(config)
        self.keys = {}
        for name in set(config["agents"].values()):
            profile = config["models"][name]
            slot = key_slot(name, profile)
            try:
                if profile.get("key_id"):
                    self.keys[name] = check_token(credentials.load(profile))
                elif slot:
                    token = (secrets or {}).get(slot)
                    if not token and profile["key_env"]:
                        token = os.environ.get(slot)
                    self.keys[name] = check_token(token)
            except ValueError as exc:
                self.keys.clear()
                raise ModelError(f"配置 {name} 的密钥不可用。{exc}") from None
        self.assigned = config["agents"].copy()
        # 即使四个角色使用同一组模型参数，也不共享连接、Cookie 或对话消息。
        self.sessions = {
            r: httpx.Client(timeout=CLIENT_TIMEOUT_SECONDS, trust_env=False, follow_redirects=False, transport=transport)
            for r in self.profiles
        }
        self.runners = {r: RunnableLambda(self._complete, name=ROLES[r]) for r in self.profiles}

    def close(self):
        for session in self.sessions.values():
            session.close()
        self.keys.clear()

    def _complete(self, job):
        role, sheet, sizes = job
        writing = sizes is None
        if writing and role not in ("basic", "review"):
            raise ModelError("只有课堂学员可以写学习笔记。")
        p = self.profiles[role]
        url = p["base_url"].rstrip("/") + "/chat/completions"
        headers = {}
        key = self.keys.get(self.assigned[role])
        if key:
            headers["Authorization"] = "Bearer " + key
        body = {
            "model": p["model"],
            "stream": False,
            "messages": [
                {"role": "system", "content": WRITING if writing else INSTRUCTION},
                {"role": "user", "content": sheet},
            ],
        }
        # 每次独立请求，不自动重试、转发或沿用对话。
        try:
            session = self.sessions[role]
            session.cookies.clear()
            response = session.post(url, headers=headers, json=body)
        except httpx.TimeoutException:
            raise ModelError(f"{ROLES[role]}请求超时，请检查网络、服务负载和模型加载状态。") from None
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError):
            raise ModelError(f"{ROLES[role]}连接失败，请检查服务地址、端口、网络和证书。") from None
        status = response.status_code
        if status != 200:
            tip = {
                400: "检查模型名称及服务是否支持非流式 Chat Completions",
                401: "检查该接口的 API 密钥是否有效",
                403: "检查模型权限",
                404: "检查接口根地址和模型 ID",
                429: "检查配额或限速",
            }.get(status, "检查模型服务与接口路径")
            raise ModelError(f"{ROLES[role]}返回 HTTP {status}，请{tip}。")
        try:
            data = response.json()
            choice = data["choices"][0]
            text = choice["message"]["content"]
        except (KeyError, TypeError, ValueError, IndexError, RecursionError):
            raise ModelError("响应缺少标准 Chat Completions 消息，未使用模拟数据代替。") from None
        if not writing and (not isinstance(text, str) or not text.strip()):
            raise ModelError("模型没有返回可用正文，请检查输出长度、推理模式和接口格式。")
        ids = [] if writing else parse_answers(text, sizes)
        model = data.get("model")
        safe_id = (
            model if isinstance(model, str) and re.fullmatch(r"[a-zA-Z0-9_./:+@-]{1,180}", model) else ""
        )
        return Reply(ids, token_counts(data.get("usage")), safe_id, Draft.parse(text) if writing else None)

    def answer(self, role, sheet, sizes):
        return self.runners[role].invoke((role, sheet, sizes))

    def write(self, role, lesson):
        return self.runners[role].invoke((role, lesson, None))

    def check(self, role):
        return self.answer(role, "共一题。请选择数字二。选项 1.一  2.二  3.三。只输出 [2]。", [3])
