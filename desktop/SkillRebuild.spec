# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, copy_metadata

here = Path(SPECPATH)
root = here.parent
resources = [(str(root / path), str(Path(path).parent)) for path in (
    "datasets/sea_tasks.json", "datasets/classroom_v3.json",
    *[f"datasets/study/fulfillment/{file}" for file in ("SKILL.md","references/规则.md","references/例外.md")],
    *[f"datasets/study/{task}/{file}" for task in ("clean","report","table") for file in ("SKILL.md","references/规则.md")],
    "templates/model_report.html", "templates/report.html",
    "configs/models.example.json", "desktop/down.svg", "desktop/up.svg",
    "datasets/teacher/tide/SKILL.md", "datasets/teacher/flag/SKILL.md",
    "datasets/teacher/buoy/SKILL.md",
)]
for package in ("langchain-core","langsmith","httpx"):
    resources += copy_metadata(package)

a = Analysis([str(here/"main.py")], pathex=[str(root),str(root/"src")],
             datas=resources, binaries=[],
             hiddenimports=collect_submodules("langchain_core") + collect_submodules("langsmith")
                           + collect_submodules("win32ctypes.core.ctypes"),
             excludes=["tkinter","matplotlib","IPython","pytest","PIL","numpy","pandas"],
             noarchive=False, optimize=0)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="SkillRebuild",
          console=False, icon=str(here/"build"/"logo.ico"), debug=False, upx=False)
coll = COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name="SkillRebuild-Behavior")
