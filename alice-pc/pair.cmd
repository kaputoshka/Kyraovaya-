@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
if not exist ".venv\Scripts\alice-pc.exe" (
    echo Сначала запустите setup.cmd.
    popd
    pause
    exit /b 1
)
".venv\Scripts\alice-pc.exe" pair
set "result=%errorlevel%"
popd
pause
exit /b %result%
