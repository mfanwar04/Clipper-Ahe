@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Mockup Clipper-Ahe
echo Menyiapkan data mockup dari proyek terbaru (video dan transkrip asli)...
backend\.venv\Scripts\python.exe frontend\mockup\build_data.py
if errorlevel 1 goto gagal
echo Membuka mockup di jendela sendiri...
start "" msedge --app="%~dp0frontend\mockup\index.html"
exit /b 0
:gagal
echo.
echo GAGAL membuat data mockup. Foto layar ini dan kirim ke Claude.
pause
