@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Label pembicara
echo Membuka halaman untuk melabeli siapa yang bicara (kiri/kanan).
echo Tonton klipnya, tekan A (kiri) / L (kanan) / S (tidak ada) saat pembicara berganti.
echo Setelah selesai klik "Salin semua hasil" lalu tempel ke chat Claude.
echo.
backend\.venv\Scripts\python.exe -m clipper label-speaker
echo.
pause
