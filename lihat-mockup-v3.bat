@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Mockup Clipper Hebat v1.0
start "" /b python frontend\mockup\serve.py 8769
timeout /t 2 >nul
start "" msedge --app="http://localhost:8769/frontend/mockup-v3/index.html"
echo Mockup berjalan. Tutup jendela ini untuk menghentikan server.
pause >nul
