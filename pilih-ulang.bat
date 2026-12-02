@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Pilih ulang klip Clipper-Ahe
echo Pilih ulang klip dengan AI dari proyek terakhir, lalu render.
echo Tanpa transkripsi ulang. Biaya AI sekitar Rp1.000-3.000.
echo JANGAN klik di dalam jendela ini.
echo.
set "HINT="
set /p "HINT=Petunjuk untuk AI (kosongkan lalu Enter untuk mode Auto): "
if defined HINT goto :with_hint
backend\.venv\Scripts\python.exe -m clipper reselect
goto :done
:with_hint
backend\.venv\Scripts\python.exe -m clipper reselect --hint "%HINT%"
:done
echo.
pause
