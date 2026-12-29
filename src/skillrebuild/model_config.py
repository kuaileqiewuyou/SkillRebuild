"""四个角色的推理配置。配置文件只含连接信息、变量名或 Windows 凭据引用。"""
from copy import deepcopy
from pathlib import Path
import json
import math
import os
import re
import secrets
import tempfile
import warnings
from urllib.parse import urlsplit

from . import credentials
from .paths import CONFIGS, ROOT

CONFIG_PATH = ROOT / "models.local.json"
TEMPLATE = CONFIGS / "models.example.json"
ROLES = {"original": "目标 Agent", "plain": "无技能对照", "basic": "影子 Agent · 基线", "review": "影子 Agent · RSI"}
FIELDS = {"base_url", "model", "key_env"}
STORED_FIELDS = FIELDS | {"key_id"}
LEGACY_FIELDS = {"temperature", "max_tokens", "timeout"}
CLIENT_TIMEOUT_SECONDS = 90
LOCAL = {"localhost", "127.0.0.1", "::1"}


def _connection(profile):
    """只保留连接信息，旧版配置中的生成参数不再生效。"""
    return {k: v for k, v in profile.items() if k in STORED_FIELDS}


def key_slot(name, profile):
    """空字符串表示使用已保存密钥或本机免密，@ 前缀只用于本次远程调用。"""
    if profile.get("key_id"):
        return ""
    if profile["key_env"]:
        return profile["key_env"]
    return "" if urlsplit(profile["base_url"]).hostname in LOCAL else "@" + name


def check_token(token):
    if not isinstance(token, str) or not re.fullmatch(r"[!-~]+", token):
        raise ValueError("API 密钥不能为空或含空格、换行及非英文字符。请只粘贴密钥本身。")
    return token


def default_profile():
    return _connection(json.loads(TEMPLATE.read_text(encoding="utf-8-sig"))["models"]["main"])


def _current_config(config):
    return {
        "models": {name: _connection(p) for name, p in config["models"].items()},
        "agents": config["agents"].copy(),
    }


def read_config():
    path = CONFIG_PATH if CONFIG_PATH.is_file() else TEMPLATE
    try:
        config = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"无法读取 {path.name}，请检查文件和 JSON 格式。") from exc
    if path == CONFIG_PATH:
        validate_config(config)
    return _current_config(config)


def validate_config(config):
    if not isinstance(config, dict) or set(config) != {"models", "agents"}:
        raise ValueError("配置只应包含 models 和 agents。")
    models, agents = config["models"], config["agents"]
    if not isinstance(models, dict) or not models:
        raise ValueError("至少保留一份模型配置。")
    if not isinstance(agents, dict) or set(agents) != set(ROLES):
        raise ValueError("请给四个角色分别指定模型配置。")
    for name, p in models.items():
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,39}", name):
            raise ValueError("配置名需以英文字母开头，最多 40 位，可含数字、下划线和短横线。")
        if not isinstance(p, dict) or not FIELDS <= p.keys() <= STORED_FIELDS | LEGACY_FIELDS:
            raise ValueError(f"{name} 字段不完整或含未知字段，请参考 configs/models.example.json。请勿写入密钥。")
        for field in ("model", "key_env", "base_url"):
            val = p[field]
            if not isinstance(val, str) or val != val.strip() or not val.isprintable():
                raise ValueError(f"{name} 的 {field} 不能带前后空格或换行。")
        if not p["model"] or len(p["model"]) > 200 or p["model"].lower().startswith(("sk-", "bearer ")):
            raise ValueError(f"请先在“配置模型”窗口填写 {name} 的模型 ID。")
        key = p["key_env"]
        if key and not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,79}", key):
            raise ValueError("请填写环境变量名，如 LAB_MODEL_KEY。粘贴密钥请切换到 API 密钥。")
        if "key_id" in p:
            if key:
                raise ValueError(f"{name} 请只选一种密钥来源。")
            credentials.target(p)
        try:
            url = urlsplit(p["base_url"])
            host = url.hostname
            port = url.port
        except ValueError:
            raise ValueError(f"{name} 的服务地址或端口不正确。") from None
        if (not host or port == 0 or url.scheme not in {"https", "http"} or url.username is not None
                or url.query or url.fragment or any(c in p["base_url"] for c in " \\?#")
                or url.path.rstrip("/").lower().endswith(("/chat/completions", "/responses"))):
            raise ValueError(f"{name} 请填写接口根地址（通常到 /v1），不要附带凭据、参数或 /chat/completions。")
        if host not in LOCAL and url.scheme != "https":
            raise ValueError(f"{name} 非本机地址需使用 HTTPS，HTTP 仅限本机回环地址。")
        # 旧版数值仅在读取时校验，保存时移除。
        t = p.get("temperature")
        if "temperature" in p and (type(t) not in (int, float) or not math.isfinite(t) or not 0 <= t <= 2):
            raise ValueError(f"{name} 温度需在 0 和 2 之间。")
        if "max_tokens" in p and (type(p["max_tokens"]) is not int or not 16 <= p["max_tokens"] <= 32768):
            raise ValueError(f"{name} 的输出上限需为 16 至 32768 的整数。")
        if "timeout" in p and (type(p["timeout"]) not in (int, float) or not 1 <= p["timeout"] <= 3600):
            raise ValueError(f"{name} 的超时时间需在 1 至 3600 秒之间。")
    for role, profile in agents.items():
        if not isinstance(profile, str) or profile not in models:
            raise ValueError(f"请给“{ROLES[role]}”选取有效的配置。")


def save_config(config):
    validate_config(config)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=CONFIG_PATH.parent, suffix=".tmp", delete=False) as fp:
            tmp = Path(fp.name)
            json.dump(_current_config(config), fp, indent=2, ensure_ascii=False)
            fp.write("\n")
        os.replace(tmp, CONFIG_PATH)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def save_editor(config, edits, source, on_cleanup_error=None):
    """先保存新的独立凭据，再原子替换 JSON。失败时保留原配置和旧密钥。"""
    result = deepcopy(config)
    if read_config() != source:
        raise ValueError("模型配置已在其他窗口更改，请重新打开后核对。")
    pending = {}
    for name, p in result["models"].items():
        old = source["models"].get(name, {})
        if name in edits:
            p.pop("key_id", None)
            if edits[name] is not None:
                pending[name] = check_token(edits[name].strip())
                p["key_env"] = ""
                p["key_id"] = secrets.token_hex(16)
        elif p.get("key_id"):
            if p["key_id"] != old.get("key_id") or credentials.target(p) != credentials.target(old):
                raise ValueError(f"{name} 的接口地址已变更，请重新粘贴 API 密钥或清除旧密钥。")
    validate_config(result)
    result = _current_config(result)
    retained = {credentials.target(p) for p in result["models"].values() if p.get("key_id")}
    obsolete = [p for p in source["models"].values()
                if p.get("key_id") and credentials.target(p) not in retained]
    written = []
    try:
        for name, token in pending.items():
            profile = result["models"][name]
            credentials.store(profile, token)
            written.append(profile)
        save_config(result)
    except Exception:
        for p in written:
            try:
                credentials.remove(p)
            except ValueError:
                (on_cleanup_error or warnings.warn)(
                    "保存失败。请在 Windows 凭据管理器中手动清除未使用的凭据 " + credentials.target(p)
                )
        raise
    for p in obsolete:
        try:
            credentials.remove(p)
        except ValueError:
            (on_cleanup_error or warnings.warn)(
                "配置已保存。请在 Windows 凭据管理器中手动清除旧凭据 " + credentials.target(p)
            )
    return result


def profiles(config):
    validate_config(config)
    return {role: _connection(config["models"][name]) for role, name in config["agents"].items()}


def comparable(config):
    group = profiles(config)
    return all(group["original"] == p for p in group.values())


def local_endpoints(config):
    """仅检查推理地址是不是回环地址，不推断服务内部是否转发。"""
    return all(urlsplit(p["base_url"]).hostname in LOCAL for p in profiles(config).values())
