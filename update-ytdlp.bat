@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Update yt-dlp
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
echo Memperbarui yt-dlp (pengunduh YouTube). Jalankan ini kalau unduhan link gagal.
echo.
backend\.venv\Scripts\python.exe -m clipper update-ytdlp
echo.
pause
