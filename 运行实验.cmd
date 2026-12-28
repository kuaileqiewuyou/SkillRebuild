@echo off
setlocal
pushd "%~dp0"
if exist "desktop\dist\SkillRebuild-Agents\SkillRebuild.exe" (
    start "" "desktop\dist\SkillRebuild-Agents\SkillRebuild.exe"
) else (
    if exist "desktop\.venv\Scripts\pythonw.exe" (
        start "" "desktop\.venv\Scripts\pythonw.exe" -B desktop\main.py
    ) else (
        python -B run_models.py menu --open
        pause
    )
)
popd
endlocal
