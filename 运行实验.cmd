@echo off
setlocal
pushd "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -B run_lab.py --open %*
) else (
    python -B run_lab.py --open %*
)
set "LAB_STATUS=%errorlevel%"
if not "%LAB_STATUS%"=="0" (
    echo 请查看上方报错和本目录的 README.md。
    pause
)
popd
exit /b %LAB_STATUS%
