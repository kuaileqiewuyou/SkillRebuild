@echo off
setlocal
for %%I in ("%~dp0.") do set "PROJECT=%%~fI"
git -c "safe.directory=%PROJECT:\=/%" -c core.quotepath=false -C "%PROJECT%" %*
exit /b %errorlevel%
