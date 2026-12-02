@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Render ulang Clipper-Ahe
echo Render ulang semua klip dari proyek terakhir (tanpa transkripsi dan tanpa AI, jadi gratis).
echo JANGAN klik di dalam jendela ini.
echo.
backend\.venv\Scripts\python.exe -m clipper render
echo.
pause
