@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Bandingkan transisi hook
echo Merender 1 klip dengan 3 gaya transisi: dip (memudar putih), flash (kilatan), cut (potong langsung).
echo JANGAN klik di dalam jendela ini.
echo.
backend\.venv\Scripts\python.exe -m clipper compare-transitions
echo.
echo Tonton ketiganya, lalu kabari Claude mana yang paling enak.
pause
