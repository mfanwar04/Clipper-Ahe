@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Kumpulkan data untuk Claude
echo Membuat satu file ZIP kecil berisi data proyek terakhir (tanpa video dan tanpa API key).
echo.
backend\.venv\Scripts\python.exe -m clipper bundle
echo.
echo Unggah file kirim-ke-claude.zip ke chat Claude.
pause
