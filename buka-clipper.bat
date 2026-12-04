@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Clipper Hebat - server (jangan tutup jendela ini selama app dipakai)
set URL=http://127.0.0.1:8765/
if not exist backend\.venv\Scripts\python.exe goto belum_setup

rem Jendela app sendiri tanpa konsol (issue #86). "diam" = dibuka lagi oleh pembaru versi lama,
rem "konsol" = cara lama (server di jendela ini + Edge), juga dipakai bila jendela app tidak bisa dibuka.
if "%~1"=="diam" goto konsol
if "%~1"=="konsol" goto konsol
if not exist backend\.venv\Scripts\pythonw.exe goto konsol
start "" backend\.venv\Scripts\pythonw.exe -m clipper app
exit /b 0

:konsol

rem Sudah berjalan? Cukup buka jendela app-nya.
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing %URL%api/health -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if not errorlevel 1 goto buka_saja

echo Menyalakan Clipper Hebat...
echo Jendela app terbuka sendiri dalam beberapa detik.
echo Biarkan jendela hitam ini terbuka. Tutup jendela ini untuk mematikan app.
echo.
rem "diam" = dibuka lagi oleh pembaru: jendela app yang masih terbuka memuat ulang sendiri.
if not "%~1"=="diam" start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for ($i = 0; $i -lt 120; $i++) { try { Invoke-WebRequest -UseBasicParsing %URL%api/health -TimeoutSec 1 | Out-Null; break } catch { Start-Sleep -Milliseconds 500 } }; try { Start-Process msedge -ArgumentList '--app=%URL%' } catch { Start-Process '%URL%' }"
rem Kode keluar 75 = sedang diperbarui (jendela pembaru mengambil alih). Baris "if errorlevel 75" harus
rem tepat sesudah serve: file .bat ini bisa ditimpa update, jadi jendela ini keluar sebelum membaca lebih jauh.
backend\.venv\Scripts\python.exe -m clipper serve --port 8765
if errorlevel 75 exit
echo.
echo Server berhenti. Jika ada pesan error di atas, foto layar ini dan kirim ke Claude.
pause
exit /b 0

:buka_saja
if "%~1"=="diam" exit /b 0
start "" msedge --app=%URL%
exit /b 0

:belum_setup
echo Aplikasi belum dipasang. Jalankan setup.bat dulu.
pause