@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    echo Установите Python 3.12 с https://www.python.org/downloads/windows/
    goto fail
)
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install --require-hashes -r requirements.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install --no-deps .
if errorlevel 1 goto fail
".venv\Scripts\alice-pc.exe" setup
if errorlevel 1 goto fail
popd
pause
exit /b 0
:fail
echo Настройка не завершена. Исправьте ошибку выше и запустите setup.cmd снова.
popd
pause
exit /b 1
