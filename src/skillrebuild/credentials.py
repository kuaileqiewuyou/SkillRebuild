"""按配置和接口地址分开保存凭据。只访问本应用创建的目标名。"""
from hashlib import sha256
import re


def target(profile):
    uid = profile["key_id"]
    if not isinstance(uid, str) or not re.fullmatch(r"[0-9a-f]{32}", uid):
        raise ValueError("无效的密钥引用，请重新粘贴 API 密钥。")
    address = profile["base_url"].rstrip("/").encode("utf-8")
    return f"SkillRebuild/{uid}/{sha256(address).hexdigest()}"


def _windows():
    try:
        try:
            from win32ctypes.pywin32 import win32cred
        except ImportError:
            import win32cred  # 已安装 pywin32 的独立 Python 环境
    except (ImportError, OSError):
        raise ValueError("无法使用 Windows 凭据管理器。请检查程序依赖，或改用环境变量。") from None
    return win32cred


def store(profile, token):
    api = _windows()
    try:
        api.CredWrite({
            "Type": api.CRED_TYPE_GENERIC,
            "TargetName": target(profile),
            "UserName": "SkillRebuild",
            "CredentialBlob": token,
            "Persist": api.CRED_PERSIST_LOCAL_MACHINE,
        })
    except Exception:
        raise ValueError("无法保存 API 密钥，请检查密钥长度和 Windows 凭据管理器。") from None


def load(profile):
    api = _windows()
    try:
        item = api.CredRead(target(profile), api.CRED_TYPE_GENERIC)
        return item["CredentialBlob"].decode("utf-16-le")
    except Exception:
        raise ValueError("此账户找不到当前接口的密钥或无法读取。请在模型配置中重新粘贴 API 密钥。") from None


def remove(profile):
    api = _windows()
    try:
        api.CredDelete(target(profile), api.CRED_TYPE_GENERIC)
    except Exception as exc:
        if getattr(exc, "winerror", None) != 1168:  # ERROR_NOT_FOUND
            raise ValueError("无法从 Windows 凭据管理器清除旧密钥。") from None
