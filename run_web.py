"""SkillRebuild Studio 启动入口：运行本地 Python 服务并打开桌面应用窗口或浏览器。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import webbrowser

ROOT = Path(__file__).resolve().parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from skillrebuild.web_server import create_server


def _find_edge_or_chrome() -> str | None:
    if os.name != "nt":
        return shutil.which("google-chrome") or shutil.which("chromium")
    candidates = [
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("PROGRAMFILES", "")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("PROGRAMFILES", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Google/Chrome/Application/chrome.exe",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return shutil.which("msedge") or shutil.which("chrome")


def _open_window(url: str, mode: str) -> None:
    if mode == "none":
        return
    if mode == "app":
        browser = _find_edge_or_chrome()
        if browser:
            try:
                subprocess.Popen([browser, f"--app={url}", "--window-size=1380,880"])
                return
            except OSError:
                pass
    webbrowser.open(url)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="启动 SkillRebuild Studio（本地科研工作台）")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=0, help="端口，默认自动分配空闲端口")
    parser.add_argument("--no-open", action="store_true", help="仅启动服务，不自动弹出窗口")
    parser.add_argument("--browser", action="store_true", help="使用默认浏览器标签页而非独立应用窗口打开")
    args = parser.parse_args(argv)

    server = create_server(ROOT, host=args.host, port=args.port)
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}"
    print(f"SkillRebuild Studio 已启动：{url}", flush=True)
    print("按 Ctrl+C 停止服务。", flush=True)

    open_mode = "none" if args.no_open else ("browser" if args.browser else "app")
    if open_mode != "none":
        threading.Timer(0.35, _open_window, args=(url, open_mode)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.run_manager.close_all()  # type: ignore[attr-defined]
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
