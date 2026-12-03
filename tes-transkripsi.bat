@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Tes Transkripsi Clipper-Ahe
echo Transkripsi penuh video proyek terakhir, dengan tampilan detail.
echo Estimasi: 2-5 menit. JANGAN klik di dalam jendela ini.
echo.
backend\.venv\Scripts\python.exe -m clipper transcribe-test
echo.
echo SELESAI / BERHENTI. Foto/screenshot seluruh layar ini dan kirim ke Claude.
pause
