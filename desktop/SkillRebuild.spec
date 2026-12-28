# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, copy_metadata

here = Path(SPECPATH)
root = here.parent
resources = [(str(root / path), str(Path(path).parent)) for path in (
    "datasets/sea_tasks.json", "templates/model_report.html", "templates/report.html",
    "configs/models.example.json", "desktop/down.svg", "desktop/up.svg"
)]
for package in ("langchain-core","langsmith","httpx"):
    resources += copy_metadata(package)

a = Analysis([str(here/"main.py")], pathex=[str(root),str(root/"src")],
             datas=resources, binaries=[],
             hiddenimports=collect_submodules("langchain_core") + collect_submodules("langsmith"),
             excludes=["tkinter","matplotlib","IPython","pytest","PIL","numpy","pandas"],
             noarchive=False, optimize=0)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="SkillRebuild",
          console=False, icon=str(here/"build"/"logo.ico"), debug=False, upx=False)
coll = COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name="SkillRebuild")
