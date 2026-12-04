@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Buat shortcut Clipper Hebat
rem Shortcut Desktop + Start Menu ke jendela app, untuk folder app yang dipasang dengan setup.bat
rem (pemasangan lewat ClipperHebat-Setup.exe sudah membuatnya sendiri).
if not exist backend\.venv\Scripts\python.exe goto belum_setup
backend\.venv\Scripts\python.exe -m clipper.install shortcut
echo.
echo Selesai. Buka Clipper Hebat dari ikon di Desktop atau Start Menu.
pause
exit /b 0

:belum_setup
echo Aplikasi belum dipasang. Jalankan setup.bat dulu.
pause
