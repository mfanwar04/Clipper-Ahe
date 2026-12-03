@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Klip permintaan
rem Daftar permintaan klip: tempel teks (nama, menit, judul) di Notepad, lalu klip dibuat dan dirender.
if not exist data mkdir data
if not exist data\permintaan.txt type nul > data\permintaan.txt
echo Notepad akan terbuka.
echo 1. Hapus isi lama bila ada, lalu tempel daftar permintaan klip, contoh:
echo      Pak Giyas
echo      10.34 - 11.54
echo      Dari 15 murid menjadi 250 murid dalam 4 tahun.
echo 2. Simpan (Ctrl+S) lalu tutup Notepad.
echo 3. Pilih video (proyek) yang sudah diproses, periksa ringkasan, tekan Enter.
echo.
start /wait notepad data\permintaan.txt
backend\.venv\Scripts\python.exe -m clipper request --file data\permintaan.txt
echo.
pause
