"""可选的本地 Qwen 服务。只从项目固定目录加载已知版本的权重和运行库。"""

import atexit
import hashlib
import os
import re
import socket
import subprocess
import time
from contextlib import contextmanager
from functools import partial
from pathlib import Path

import httpx

MODEL = "Qwen2.5-1.5B-Instruct"
_HOST = "127.0.0.1"
_GGUF_BYTES = 1_117_320_736
_GGUF_SHA = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
_SERVER_SHA = "5f380ace43f059afd4283e3f486f2bf92993e6b9fe55396aebb362c6d9fec885"
# llama.cpp b13793 Windows Vulkan，清单包括服务器、所需 DLL 和 OpenMP 许可证。
_BIN_SHA = "70917ea29d05845cf5767e1007f8df52b3fea34bb07056511929e5736568c5c2"
_HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _paths(root):
    folder = Path(root).resolve() / "本地推理"
    return folder / "bin" / "llama-server.exe", folder / "qwen1.5.gguf"


def available(root: Path) -> bool:
    """供界面快速判断是否安装，开始实验前另做完整的内容校验。"""
    try:
        exe, weights = _paths(root)
        return (
            os.name == "nt"
            and all(
                not p.is_symlink() and not p.is_junction() for p in (exe, weights, exe.parent, weights.parent)
            )
            and exe.is_file()
            and weights.is_file()
            and weights.stat().st_size == _GGUF_BYTES
        )
    except (OSError, RuntimeError):
        return False


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _verify(root):
    if not available(root):
        raise RuntimeError("未找到可用的本地 Qwen 推理包。请检查项目的“本地推理”目录。")
    exe, weights = _paths(root)
    try:
        manifest = hashlib.sha256()
        for file in sorted(exe.parent.iterdir(), key=lambda p: p.name):
            if file.is_symlink() or not file.is_file():
                raise RuntimeError("本地推理目录中出现了未知路径。")
            digest = _digest(file)
            if file == exe and digest != _SERVER_SHA:
                raise RuntimeError("本地推理程序校验失败，未启动服务。")
            manifest.update(f"{file.name} {digest}\n".encode())
        if manifest.hexdigest() != _BIN_SHA or _digest(weights) != _GGUF_SHA:
            raise RuntimeError("本地推理库或权重校验失败，未启动服务。")
    except OSError:
        raise RuntimeError("无法读取本地推理包，请检查文件权限。") from None
    return exe, weights


def _profile(port):
    return {"model": MODEL, "key_env": "", "base_url": f"http://{_HOST}:{port}/v1"}


def profile_template() -> dict:
    """仅用于配置预览。实际请求必须使用 local_profile 分配的临时端口。"""
    return _profile(1)


def _options(exe):
    # 不继承服务选项、追踪、代理、密钥和可指定其他运行库的环境变量。
    allowed = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE", "PROGRAMDATA"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env["PATH"] = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32")
    return {"cwd": exe.parent, "env": env, "creationflags": _HIDDEN, "stdin": subprocess.DEVNULL}


def _device(exe, options):
    try:
        probe = subprocess.run(
            [str(exe), "--list-devices"],
            **options,
            timeout=12,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "none"
    devices = re.findall(r"^\s*(Vulkan\d+):\s*(.*)$", probe.stdout.decode(errors="replace"), re.MULTILINE)
    return next(
        (name for name, description in devices if "NVIDIA" in description.upper()),
        devices[0][0] if devices else "none",
    )


def _stop(child):
    """只使用本次创建的进程句柄，绝不按名称或端口结束其他服务。"""
    if child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=5)


def _wait_ready(child, profile):
    deadline = time.monotonic() + 90
    with httpx.Client(timeout=1, trust_env=False, follow_redirects=False) as session:
        while time.monotonic() < deadline and child.poll() is None:
            try:
                response = session.get(profile["base_url"] + "/models")
                if response.status_code == 200:
                    data = response.json()
                    if data["data"][0]["id"] == MODEL and child.poll() is None:
                        return
                    break
            except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
                pass
            time.sleep(0.15)
    raise RuntimeError("本地 Qwen 服务未能就绪，请检查可用内存和 Vulkan 驱动。")


@contextmanager
def local_profile(root: Path):
    """启动独立本机实例，正常退出、取消或异常后自动关闭。"""
    exe, weights = _verify(root)
    options = _options(exe)
    try:
        device = _device(exe, options)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind((_HOST, 0))
            port = sock.getsockname()[1]
        args = [
            str(exe),
            "-m",
            str(weights),
            "--alias",
            MODEL,
            "--host",
            _HOST,
            "--port",
            str(port),
            "--no-webui",
            "--no-slots",
            "--parallel",
            "1",
            "-c",
            "8192",
            "--temp",
            "0",
            "--seed",
            "42",
            "--n-predict",
            "600",
            "--device",
            device,
            "-ngl",
            "0" if device == "none" else "99",
        ]
        child = subprocess.Popen(args, **options, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise RuntimeError("无法启动本地 Qwen 程序，请检查推理包与本机权限。") from None
    close_child = partial(_stop, child)
    atexit.register(close_child)
    try:
        profile = _profile(port)
        _wait_ready(child, profile)
        yield profile
    finally:
        close_child()
        atexit.unregister(close_child)
