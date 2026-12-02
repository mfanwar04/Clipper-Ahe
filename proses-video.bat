@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Clipper-Ahe
rem Cara pakai: drag-and-drop file video ke file ini, atau klik dua kali lalu tempel path / link YouTube.

set "INPUT=%~1"
if defined INPUT goto :got_input
set /p "INPUT=Tempel path video atau link YouTube lalu tekan Enter: "
:got_input
rem buang tanda kutip hasil "Copy as path" dan spasi di ujung
if defined INPUT set "INPUT=%INPUT:"=%"
if not defined INPUT goto :no_input

echo.
echo Video: %INPUT%
echo.
echo Mode pemilihan klip:
echo   1. Auto    - AI mencari momen terbaik
echo   2. Arahan  - beri petunjuk ke AI
echo   3. Manual  - tentukan menit sendiri
set "MODE=1"
set /p "MODE=Pilih 1, 2, atau 3 (Enter = 1): "
if "%MODE%"=="2" goto :mode_hint
if "%MODE%"=="3" goto :mode_manual

:mode_auto
backend\.venv\Scripts\python.exe -m clipper run "%INPUT%"
goto :done

:mode_hint
set "HINT="
set /p "HINT=Petunjuk untuk AI, contoh: cari bagian yang bahas harga: "
backend\.venv\Scripts\python.exe -m clipper run "%INPUT%" --hint "%HINT%"
goto :done

:mode_manual
set "RANGE="
set /p "RANGE=Rentang klip, contoh 12:30-13:45: "
backend\.venv\Scripts\python.exe -m clipper run "%INPUT%" --manual "%RANGE%"
goto :done

:no_input
echo.
echo Tidak ada video yang dimasukkan.
echo Cara pakai: drag file video ke proses-video.bat, atau tempel path-nya di sini.

:done
echo.
pause
exit /b 0
