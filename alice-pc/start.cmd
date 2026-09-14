@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
if not exist ".venv\Scripts\alice-pc.exe" (
    echo Сначала запустите setup.cmd.
    goto fail
)
where ngrok >nul 2>nul
if errorlevel 1 (
    echo Установите ngrok и добавьте его в PATH: https://ngrok.com/download/windows
    goto fail
)
".venv\Scripts\python.exe" -c "from alice_pc.config import DEFAULT_CONFIG, load_settings; load_settings(DEFAULT_CONFIG)"
if errorlevel 1 goto fail
start "Alice PC - HTTPS" ngrok http 8000 --inspect=false
".venv\Scripts\alice-pc.exe" serve
popd
echo Обработчик остановлен. Закройте также окно ngrok.
pause
exit /b 0
:fail
popd
pause
exit /b 1
