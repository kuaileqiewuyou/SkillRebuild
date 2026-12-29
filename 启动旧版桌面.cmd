@echo off
setlocal
pushd "%~dp0"
if exist "desktop\dist\SkillRebuild-Research\SkillRebuild.exe" (
    start "" "desktop\dist\SkillRebuild-Research\SkillRebuild.exe"
) else (
    if exist "desktop\.venv\Scripts\pythonw.exe" (
        start "" "desktop\.venv\Scripts\pythonw.exe" -B desktop\main.py
    ) else (
        python -B desktop\main.py
        pause
    )
)
popd
endlocal
