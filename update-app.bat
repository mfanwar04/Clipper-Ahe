@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Perbarui Clipper-Ahe
echo Mengambil versi terbaru aplikasi dari GitHub (data, video, dan pengaturan Anda tidak disentuh).
echo.
where git >nul 2>nul
if errorlevel 1 (
  echo Git belum terpasang. Pasang dulu: winget install Git.Git
  goto :end
)
git pull --ff-only
:end
echo.
pause
