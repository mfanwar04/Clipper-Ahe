@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Bersihkan hasil generate
echo Menampilkan pemakaian ruang, lalu kamu memilih apa yang dihapus.
echo Model Whisper, pengaturan, dan API key TIDAK akan dihapus.
echo.
backend\.venv\Scripts\python.exe -m clipper clean
echo.
pause
