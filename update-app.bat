@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Perbarui Clipper Hebat
if not exist backend\.venv\Scripts\python.exe goto belum_setup
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
rem Pembaru berjalan di jendela sendiri (menu: update ke versi terbaru / kembali ke versi sebelumnya),
rem karena file .bat ini bisa ikut ditimpa saat update. Data, video, pengaturan, kunci API tidak disentuh.
start "Perbarui Clipper Hebat" backend\.venv\Scripts\python.exe -m clipper.updater
exit /b 0

:belum_setup
echo Aplikasi belum dipasang. Jalankan setup.bat dulu.
pause
