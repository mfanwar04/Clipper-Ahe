@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Tes GPU Clipper-Ahe
echo Tes kecepatan transkripsi (sekitar 5-10 menit). Jangan tutup jendela ini.
echo Memakai video proyek terakhir.
echo.
backend\.venv\Scripts\python.exe -m clipper bench
echo.
echo SELESAI. Foto/screenshot seluruh hasil di atas dan kirim ke Claude.
pause
