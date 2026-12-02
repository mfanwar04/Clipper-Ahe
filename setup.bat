@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Setup Clipper-Ahe
echo ============================================
echo   SETUP CLIPPER-AHE  (cukup dijalankan sekali)
echo ============================================
echo.

where uv >nul 2>nul
if errorlevel 1 (
  echo [1/4] Menginstal uv ^(pengelola Python^)...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
)
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 goto :error

echo [2/4] Menginstal Python dan library. Unduhan sekitar 2-3 GB, bisa 10-30 menit...
pushd backend
uv sync --python 3.12
if errorlevel 1 ( popd & goto :error )
popd

if exist "tools\ffmpeg\bin\ffmpeg.exe" goto :ffmpeg_ok
echo [3/4] Mengunduh FFmpeg...
if not exist tools mkdir tools
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='Stop';" ^
  "$base='https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/';" ^
  "try { Invoke-WebRequest ($base+'ffmpeg-n8.1-latest-win64-gpl-8.1.zip') -OutFile tools\ffmpeg.zip } catch { Invoke-WebRequest ($base+'ffmpeg-master-latest-win64-gpl.zip') -OutFile tools\ffmpeg.zip };" ^
  "Expand-Archive tools\ffmpeg.zip -DestinationPath tools\ffmpeg_tmp -Force;" ^
  "$dir = Get-ChildItem tools\ffmpeg_tmp -Directory | Select-Object -First 1;" ^
  "Move-Item $dir.FullName tools\ffmpeg;" ^
  "Remove-Item tools\ffmpeg_tmp -Recurse -Force; Remove-Item tools\ffmpeg.zip"
if not exist "tools\ffmpeg\bin\ffmpeg.exe" goto :error
:ffmpeg_ok

echo [4/4] Mengecek sistem...
backend\.venv\Scripts\python.exe -m clipper check
echo.
echo ============================================
echo   SETUP SELESAI
echo   Langkah berikutnya: jalankan atur-api-key.bat
echo ============================================
pause
exit /b 0

:error
echo.
echo SETUP GAGAL. Foto/screenshot layar ini dan kirim ke Claude.
pause
exit /b 1
