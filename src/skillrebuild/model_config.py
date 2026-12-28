"""四个封闭课堂角色的推理配置。只保存密钥变量名，不读取其他程序的凭据。"""
from pathlib import Path
import json
import math
import os
import re
import tempfile
from urllib.parse import urlsplit

from .paths import CONFIGS, ROOT

CONFIG_PATH = ROOT / "models.local.json"
TEMPLATE = CONFIGS / "models.example.json"
ROLES = {"original": "目标 Agent", "plain": "无技能对照", "basic": "影子 Agent · 基线", "review": "影子 Agent · RSI"}
FIELDS = {"base_url", "model", "key_env", "temperature", "max_tokens", "timeout"}
LOCAL = {"localhost", "127.0.0.1", "::1"}


def read_config():
    path = CONFIG_PATH if CONFIG_PATH.is_file() else TEMPLATE
    try:
        config = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"无法读取 {path.name}，请检查文件和 JSON 格式。") from exc
    if path == CONFIG_PATH:
        validate_config(config)
    return config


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
        if not isinstance(p, dict) or set(p) != FIELDS:
            raise ValueError(f"{name} 字段不完整或含未知字段，请参考 configs/models.example.json。请勿写入密钥。")
        for field in ("model", "key_env", "base_url"):
            val = p[field]
            if not isinstance(val, str) or val != val.strip() or not val.isprintable():
                raise ValueError(f"{name} 的 {field} 不能带前后空格或换行。")
        if not p["model"] or len(p["model"]) > 200 or p["model"].lower().startswith(("sk-", "bearer ")):
            raise ValueError(f"请先在“配置模型”窗口填写 {name} 的模型 ID。")
        key = p["key_env"]
        if key and not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,79}", key):
            raise ValueError("请填写环境变量名，如 LAB_MODEL_KEY，不要粘贴密钥。")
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
        if host not in LOCAL and not key:
            raise ValueError(f"{name} 远程模型须填写密钥环境变量名。")
        t = p["temperature"]
        if type(t) not in (int, float) or not math.isfinite(t) or not 0 <= t <= 2:
            raise ValueError(f"{name} 温度需在 0 和 2 之间。")
        if type(p["max_tokens"]) != int or not 16 <= p["max_tokens"] <= 32768:
            raise ValueError(f"{name} 的输出上限需为 16 至 32768 的整数。")
        if type(p["timeout"]) not in (int, float) or not 1 <= p["timeout"] <= 3600:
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
            json.dump(config, fp, indent=2, ensure_ascii=False)
            fp.write("\n")
        os.replace(tmp, CONFIG_PATH)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def profiles(config):
    validate_config(config)
    return {role: config["models"][name] for role, name in config["agents"].items()}


def comparable(config):
    group = profiles(config)
    return all(group["original"] == p for p in group.values())


def local_endpoints(config):
    """仅检查推理地址是不是回环地址，不推断服务内部是否转发。"""
    return all(urlsplit(p["base_url"]).hostname in LOCAL for p in profiles(config).values())
