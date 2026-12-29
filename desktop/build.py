"""Build the Windows folder edition. Run with desktop/.venv/Scripts/python.exe."""

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent


def build():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from art import logo
    from PySide6.QtWidgets import QApplication

    _app = QApplication([])
    dist = HERE / "dist" / "SkillRebuild-Behavior"
    if dist.exists() and any(item.name not in {"SkillRebuild.exe", "_internal"} for item in dist.iterdir()):
        raise RuntimeError("技能实验目录中有额外文件，已取消覆盖。")
    if any((dist / name).exists() for name in ("models.local.json", "实验结果", "模型结果", "复现实验")):
        raise RuntimeError("打包目录中有个人数据，请先将其移到其他位置。")
    (HERE / "build").mkdir(exist_ok=True)
    if not logo(256, 1).save(str(HERE / "build" / "logo.ico"), "ICO"):
        raise RuntimeError("无法生成桌面图标")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--log-level",
            "WARN",
            "--distpath",
            str(HERE / "dist"),
            "--workpath",
            str(HERE / "build"),
            str(HERE / "SkillRebuild.spec"),
        ],
        cwd=BASE,
        check=True,
    )


if __name__ == "__main__":
    build()
