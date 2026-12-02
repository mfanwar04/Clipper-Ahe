@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Atur API key
echo Pilih provider:
echo   1. Anthropic (Claude)  - pemilih klip
echo   2. OpenAI              - pemilih klip / transkripsi
echo   3. Gemini              - pemilih klip (ada versi gratis)
echo   4. Groq                - transkripsi cepat
set /p CHOICE=Ketik nomor (1-4): 
set PROVIDER=
if "%CHOICE%"=="1" set PROVIDER=anthropic
if "%CHOICE%"=="2" set PROVIDER=openai
if "%CHOICE%"=="3" set PROVIDER=gemini
if "%CHOICE%"=="4" set PROVIDER=groq
if "%PROVIDER%"=="" ( echo Pilihan tidak valid. & pause & exit /b 1 )
backend\.venv\Scripts\python.exe -m clipper set-key %PROVIDER%
pause
