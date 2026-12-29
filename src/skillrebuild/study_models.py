"""自建文本任务的推理客户端。各角色独立请求，只交付最终文本和计量字段。"""

import math
import os
import re

import httpx

from . import credentials
from .model_config import CLIENT_TIMEOUT_SECONDS, check_token, key_slot, validate_config

_ROLES = {"target": "目标模型", "builder": "重建模型", "evaluator": "评测模型"}
FLASH_OPTIONS = {"thinking": {"type": "disabled"}, "temperature": 0, "max_tokens": 1024}


def official_flash(profile):
    return profile.get("model") == "deepseek-flash" and profile.get("base_url", "").rstrip("/") in (
        "https://api.deepseek.com",
        "https://api.deepseek.com/v1",
    )


def flash_range(usage):
    """官方 Flash 费率快照，按闲时和高峰分别估算。无缓存明细时不猜测。"""
    low = 0.0
    for row in usage:
        prompt, cached, output = (
            _count(row.get(k)) for k in ("prompt_tokens", "prompt_cache_hit_tokens", "completion_tokens")
        )
        if None in (prompt, cached, output) or cached > prompt:
            return None
        low += (prompt - cached + cached * 0.02 + output * 4) / 1_000_000
    return [low, 2 * low] if usage else None


class StudyModelError(RuntimeError):
    """可直接展示给用户的简短错误，不包含服务正文、密钥或请求内容。"""


def _count(value):
    return value if type(value) is int and value >= 0 else None


def estimate(bindings, prices, usage) -> float | None:
    """按各配置每百万输入、输出 token 的美元单价估算。缺项时不报告部分费用。"""
    if not usage:
        return None
    total = 0.0
    try:
        for row in usage:
            rate = prices[bindings[row["role"]]]
            for side, field in (("input", "prompt_tokens"), ("output", "completion_tokens")):
                price = rate[side]
                count = _count(row[field])
                if count is None or type(price) not in (int, float) or price < 0 or not math.isfinite(price):
                    return None
                total += price * count
    except (KeyError, TypeError, OverflowError):
        return None
    return total / 1_000_000 if math.isfinite(total) else None


def _secret(name, profile, secrets):
    try:
        if profile.get("key_id"):
            return check_token(credentials.load(profile))
        slot = key_slot(name, profile)
        if not slot:
            return None
        token = (secrets or {}).get(slot)
        if not token and profile["key_env"]:
            token = os.environ.get(slot)
        return check_token(token)
    except (OSError, ValueError):
        raise StudyModelError(f"配置 {name} 的密钥不可用，请检查凭据或环境变量。") from None


class StudyModels:
    """仅使用传入的三项绑定。每次调用一个独立的非流式 Chat Completions 请求。"""

    def __init__(self, config, bindings, secrets=None, transport=None):
        try:
            validate_config(config)
        except (ValueError, TypeError, OverflowError):
            raise StudyModelError("模型配置无效，请在模型设置中核对接口、模型和密钥来源。") from None
        if (
            not isinstance(bindings, dict)
            or set(bindings) != set(_ROLES)
            or any(not isinstance(name, str) or name not in config["models"] for name in bindings.values())
        ):
            raise StudyModelError("请给目标、重建和评测三个角色分别选择已配置的模型。")

        self._bindings = bindings.copy()
        self.sampling = {}
        self.local_seed = {}
        self._profiles = {name: config["models"][name].copy() for name in dict.fromkeys(bindings.values())}
        self._keys = {name: _secret(name, profile, secrets) for name, profile in self._profiles.items()}
        # 直接调用 HTTP，绕过旧版的追踪和消息链，不传入工具或先前轮次。
        self._sessions = {
            role: httpx.Client(
                timeout=CLIENT_TIMEOUT_SECONDS, trust_env=False, follow_redirects=False, transport=transport
            )
            for role in _ROLES
        }

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self._keys.clear()
        for client in self._sessions.values():
            client.close()
        self._sessions.clear()

    def complete(self, role: str, system: str, user: str, *, schema=None) -> dict:
        if not self._sessions:
            raise StudyModelError("本次实验的模型连接已关闭。")
        if not isinstance(role, str) or role not in self._bindings:
            raise StudyModelError("所选模型角色无效。")
        if not isinstance(system, str) or not isinstance(user, str) or not user.strip():
            raise StudyModelError("请提供有效的文本任务。")

        name = self._bindings[role]
        profile = self._profiles[name]
        key = self._keys[name]
        body = {
            "model": profile["model"],
            "stream": False,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if schema is not None:
            body["response_format"] = {"type": "json_object", "schema": schema}
        if official_flash(profile):
            body.update(FLASH_OPTIONS)
        if role in self.sampling:
            body["temperature"] = self.sampling[role]["temperature"]
            body["top_p"] = self.sampling[role]["top_p"]
        if role in self.local_seed:
            body["seed"] = self.local_seed[role]
            self.local_seed[role] += 1
        label = _ROLES[role]
        session = self._sessions[role]
        try:
            session.cookies.clear()
            response = session.post(
                profile["base_url"].rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {key}"} if key else {},
                json=body,
            )
        except httpx.TimeoutException:
            raise StudyModelError(f"{label}请求超时，请检查服务负载与模型加载状态。") from None
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError, OSError):
            raise StudyModelError(f"{label}连接失败，请检查接口地址和网络。") from None

        if response.status_code != 200:
            tip = {
                400: "检查模型是否支持非流式 Chat Completions",
                401: "核对接口密钥",
                403: "检查模型使用权限",
                404: "核对接口根地址与模型 ID",
                429: "检查限速与剩余额度",
            }.get(response.status_code, "检查模型服务")
            raise StudyModelError(f"{label}返回 HTTP {response.status_code}，请{tip}。")
        try:
            data = response.json()
            choice = data["choices"][0]
            message = choice["message"]
            text = message["content"]
        except (ValueError, IndexError, KeyError, TypeError, RecursionError):
            raise StudyModelError(f"{label}未返回标准的 Chat Completions 文本。") from None
        if choice.get("finish_reason") == "length":
            raise StudyModelError(f"{label}输出被截断，请检查服务的输出长度限制。")
        if message.get("tool_calls") or message.get("function_call"):
            raise StudyModelError(f"{label}请求调用工具，本实验仅接收文本。")
        if not isinstance(text, str) or not text.strip():
            raise StudyModelError(f"{label}没有返回有效正文。")
        model = data.get("model")
        if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9_./:+@-]{1,200}", model):
            model = profile["model"]
        # 回环服务有时使用很短的占位密钥，避免将普通文本中的单个数字视作密钥。
        if key and (
            key == text.strip()
            or key == model
            or f"Bearer {key}" in text
            or (len(key) >= 8 and (key in text or key in model))
        ):
            raise StudyModelError(f"{label}返回了凭据信息，已丢弃本次响应。")
        usage = data.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        prompt = _count(usage.get("prompt_tokens"))
        completion = _count(usage.get("completion_tokens"))
        total = _count(usage.get("total_tokens"))
        if total is None and prompt is not None and completion is not None:
            total = prompt + completion
        result = {
            "text": text,
            "model": model,
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": total,
        }
        if official_flash(profile):
            result["prompt_cache_hit_tokens"] = _count(usage.get("prompt_cache_hit_tokens"))
        if "seed" in body:
            result["local_seed"] = body["seed"]
        return result
