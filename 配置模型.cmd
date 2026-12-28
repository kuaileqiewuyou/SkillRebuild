@echo off
setlocal
pushd "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set "LAB_PY=python"
if exist ".venv\Scripts\python.exe" set "LAB_PY=.venv\Scripts\python.exe"
"%LAB_PY%" -B model_setup.py
set "LAB_STATUS=%errorlevel%"
if not "%LAB_STATUS%"=="0" echo 如需帮助，请查看docs\模型实验说明.md。
if not "%LAB_STATUS%"=="0" pause
popd
exit /b %LAB_STATUS%
