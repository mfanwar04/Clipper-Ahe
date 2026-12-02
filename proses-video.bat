@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Clipper-Ahe
rem Cara pakai: drag-and-drop file video ke file ini, atau klik dua kali lalu tempel link YouTube.
set "INPUT=%~1"
if "%INPUT%"=="" set /p INPUT=Tempel path video atau link YouTube lalu tekan Enter: 
if "%INPUT%"=="" exit /b 1
echo.
echo Mode pemilihan klip:
echo   1. Auto    - AI mencari momen terbaik
echo   2. Arahan  - beri petunjuk ke AI
echo   3. Manual  - tentukan menit sendiri
set MODE=1
set /p MODE=Pilih (1/2/3, Enter = 1): 
set "EXTRA="
if "%MODE%"=="2" (
  set /p HINT=Petunjuk untuk AI, mis. "cari bagian yang bahas harga": 
)
if "%MODE%"=="3" (
  set /p RANGE=Rentang klip, mis. 12:30-13:45: 
)
if "%MODE%"=="2" backend\.venv\Scripts\python.exe -m clipper run "%INPUT%" --hint "%HINT%"
if "%MODE%"=="3" backend\.venv\Scripts\python.exe -m clipper run "%INPUT%" --manual "%RANGE%"
if not "%MODE%"=="2" if not "%MODE%"=="3" backend\.venv\Scripts\python.exe -m clipper run "%INPUT%"
echo.
pause
