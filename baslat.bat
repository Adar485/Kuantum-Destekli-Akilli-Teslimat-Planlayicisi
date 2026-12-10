@echo off
setlocal
title QUANTUM Baslatici

rem Resolve paths from this file, regardless of the current working directory.
if not exist "%~dp0backend\.env" (
    echo HATA: backend\.env bulunamadi. Once veritabani ayarlarini yapin.
    goto :failure
)
if not exist "%~dp0node_modules\next\package.json" (
    echo HATA: Frontend paketleri eksik. Proje ana klasorunde npm ci calistirin.
    goto :failure
)
where py >nul 2>&1
if errorlevel 1 (
    echo HATA: Python Launcher bulunamadi. Python 3.10 kurulumunu kontrol edin.
    goto :failure
)
py -3.10 -c "import sys; sys.exit(0)" >nul 2>&1
if errorlevel 1 (
    echo HATA: Python 3.10 calistirilamadi. py -3.10 komutunu kontrol edin.
    goto :failure
)
where node >nul 2>&1
if errorlevel 1 (
    echo HATA: Node.js bulunamadi. Node.js kurulumunu kontrol edin.
    goto :failure
)
where npm >nul 2>&1
if errorlevel 1 (
    echo HATA: npm bulunamadi. Node.js kurulumunu kontrol edin.
    goto :failure
)

echo PostgreSQL servisinin calisiyor olmasi gerekir. pgAdmin acik olmak zorunda degil.
echo API, hesaplama iscisi ve frontend ayri pencerelerde baslatiliyor...

start "QUANTUM Backend - 8000" /D "%~dp0backend" "%ComSpec%" /d /k "py -3.10 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
start "QUANTUM Worker" /D "%~dp0backend" "%ComSpec%" /d /k "py -3.10 -m app.worker"
start "QUANTUM Frontend - 3000" /D "%~dp0" "%ComSpec%" /d /k "npm run dev -- --port 3000"

echo.
echo Servisler hazir oldugunda: http://127.0.0.1:3000/giris
echo API dokumantasyonu: http://127.0.0.1:8000/docs
echo Durdurmak icin acilan her pencerede Ctrl+C kullanin.
echo Zaten calisan servisler varsa once onlari durdurun.
exit /b 0

:failure
echo.
pause
exit /b 1
