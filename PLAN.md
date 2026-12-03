# Clipper-Ahe — Rencana Produk (v1)

Dokumen ini adalah hasil sesi "grill me" dan menjadi acuan pembangunan.

## 1. Konsep

App lokal di laptop Windows yang mengubah video panjang (podcast, live stream, YouTube)
menjadi klip pendek vertikal 30–90 detik untuk TikTok, Reels, dan Shorts.

- **Pengguna:** pemilik dan tim internal AHE (bukan SaaS publik).
- **Sifat:** semi-otomatis. AI mengusulkan kandidat klip, pengguna mereview dan approve, lalu klip dirender.
- **Volume:** sekitar 1 video sumber per minggu, durasi 16–30 menit, maksimal 10 klip per video
  (AI boleh mengembalikan lebih sedikit kalau momen bagus tidak cukup).
- **Pengguna bukan programmer:** semua operasi (termasuk update) dilakukan lewat tombol.

## 2. Perangkat target

- Windows 11, RAM 16 GB, GPU GTX 1650 Laptop (4 GB VRAM).
- Semua proses dan render berjalan lokal. Web UI dibuka di `http://localhost` (bisa juga lewat IP LAN).
- Pekerjaan diproses satu per satu (antrian), tidak paralel.

## 3. Pipeline

1. **Input:** upload file lokal atau link YouTube (yt-dlp terintegrasi; hanya konten milik sendiri).
2. **Transkripsi** dengan timestamp per kata. Bahasa Indonesia dan Inggris (deteksi otomatis).
   - Pilihan mesin: `faster-whisper` lokal (default, model `large-v3-turbo` int8), OpenAI API, Groq API.
   - **Koreksi transkrip setelah selesai (permintaan pengguna 2026-12-03):** sebelum memilih klip, pengguna bisa membenahi kata yang salah dengar (mis. "pelak" -> "plak", nama, istilah) di halaman transkrip sambil mendengar audionya; perbaikan tetap sinkron dengan timestamp per kata sehingga subtitle, teaser, dan judul memakai kata yang benar. Perbaikan berulang bisa disimpan ke kamus koreksi (`transcription.replacements`).
3. **Pemilihan klip** dengan 3 mode:
   - **Auto:** LLM mencari momen terbaik (hook kuat, bisa berdiri sendiri, punya punchline/insight, 30–90 detik).
   - **Manual:** pengguna mengetik rentang waktu (mis. `12:30 – 13:45`).
   - **Arahan:** pengguna memberi petunjuk (mis. "cari bagian yang bahas harga", "fokus di menit 5–15").
   - Provider LLM: Anthropic (default), OpenAI, Gemini. Nama model diketik bebas di pengaturan.
   - Output LLM berupa JSON: start, end, judul, hook, skor 1–100, alasan.
   - Prompt kriteria bisa diedit pengguna di pengaturan.
4. **Validasi:** batas klip digeser ke awal/akhir kalimat terdekat; kandidat yang durasinya tidak sesuai dibuang.
5. **Review & edit** (lihat bagian 5).
6. **Render:** reframe, subtitle, hook, watermark, lalu export.

## 4. Fitur render

### Reframe
- **1 orang:** crop otomatis mengikuti wajah (MediaPipe).
- **2 orang**, ada 2 opsi:
  - **Gantian** (default): crop pindah ke pembicara aktif (deteksi gerakan bibir), dengan jeda supaya kamera tidak loncat-loncat.
  - **Atas-bawah** (split).
  - Layout kanan-kiri tidak dipakai.

### Subtitle
- Mesin v1: subtitle animasi **ASS + FFmpeg (libass)**, dengan 4–5 template animasi
  (pop-in/bounce per kata, highlight kata aktif, kotak warna, scale, fade, slide).
- Bisa dikonfigurasi: font, ukuran, warna, warna highlight, outline, posisi, jumlah kata per baris, gaya animasi.
- Konfigurasi bisa disimpan sebagai preset (mis. "Brand AHE").
- Teks subtitle bisa diedit sebelum render.
- Arsitektur memakai **slot mesin subtitle** supaya mesin motion graphic (v2) bisa ditambahkan tanpa bongkar ulang.

### Tambahan
- **Teks hook** di 2–3 detik pertama (opsional).
- **Watermark/logo** dengan posisi dan transparansi yang bisa diatur.
- **Metadata per klip:** judul, caption, hashtag (bahasa mengikuti video, bisa dipaksa ID/EN), tombol salin satu klik.

## 5. Editor klip (v1)

- Video player dengan preview.
- Timeline dengan waveform.
- Trim start/end (termasuk tombol geser ±0,5 detik).
- Edit teks subtitle.
- Tombol render ulang.

## 6. Export (terinspirasi CapCut)

- Resolusi: 720p / 1080p / 2K / 4K. Muncul peringatan kalau resolusi melebihi resolusi sumber.
- FPS: 24 / 25 / 30 / 50 / 60.
- Bitrate: Rendah / Rekomendasi / Tinggi / Custom (Mbps).
- Codec: H.264 / HEVC (NVENC jika tersedia).
- Rasio: 9:16, 1:1, 4:5.
- Format: MP4, audio AAC.

## 7. Teknis

- **Backend:** Python, FastAPI, FFmpeg, faster-whisper, MediaPipe, yt-dlp.
- **Frontend:** React (sudah di-build dan disimpan di repo, jadi laptop tidak butuh Node.js).
  Wajib responsif, cepat, intuitif, dan mudah dipakai. Desain dibuat dengan skill UI/UX.
- **Penyimpanan:** folder proyek lokal (`projects/<nama-video>/` berisi sumber, transkrip, klip) + SQLite
  untuk riwayat proyek. Ada tombol untuk menghapus video sumber.
- **API key:** diisi di halaman pengaturan dan disimpan lokal saja (tidak masuk Git).

## 8. Instalasi & update

- `setup.bat` (dijalankan sekali): memakai `uv` untuk menginstal Python, library, FFmpeg, dan library CUDA.
- `start.bat`: menjalankan server dan otomatis membuka browser.
- **Bentuk aplikasi (keputusan pengguna 2026-12-03, opsi C "web app yang terasa seperti aplikasi"):** UI dibangun sebagai web app lokal (FastAPI + React), dibuka lewat **shortcut desktop berikon AHE** yang membuka **jendela sendiri** (mode aplikasi Edge/Chrome: tanpa bilah alamat/tab); jendela server disembunyikan. Tim bisa membuka dari laptop/HP lain di Wi-Fi yang sama. Bukan `.exe` PyInstaller (2-3 GB, sering ditandai Defender/SmartScreen, update berat); installer `.exe` baru dipertimbangkan bila app dibagikan ke cabang lain.
- Tombol **Update app** (mengunduh versi terbaru dari repo GitHub publik) dan **Update yt-dlp**.

## 9. Urutan pembangunan

1. Pipeline inti: transkripsi → pilih klip → potong → reframe → subtitle (bisa dites).
2. UI dasar: upload, **koreksi transkrip** (bagian 3 butir 2), daftar kandidat, **daftar permintaan klip** (tempel teks berisi nama, rentang menit, dan judul per klip; salah ketik waktu dibetulkan, entri ganda dibuang, judul dipakai apa adanya, klip ditambahkan ke video yang sudah ditranskripsi; logikanya sudah ada di `clipper/requests.py` + `klip-permintaan.bat`, web app tinggal membuat halamannya), render.
3. Editor: timeline + waveform, trim, edit subtitle.
4. Pengaturan lengkap, preset, dan export.
5. Installer (`setup.bat` / `start.bat`) + tombol update.

## 10. Risiko

1. Kecepatan Whisper di GTX 1650 masih perkiraan (sekitar 3–10 menit per video 30 menit), harus diukur di laptop asli.
2. yt-dlp bisa rusak sewaktu-waktu karena perubahan di YouTube (mitigasi: tombol update).
3. Kualitas pemilihan klip bergantung pada prompt; butuh beberapa putaran tuning dengan video asli.
   Kualitas tiap provider LLM juga bisa berbeda.
4. Lingkup v1 cukup besar (timeline waveform, export lengkap), jadi dibangun bertahap dan bisa dicoba per tahap.

## 11. Backlog v2

Dari analisis video acuan `dr_tirta.mp4` (belum dibuat di v1):
- Transisi "kertas sobek" dan tekstur kertas pada shot pembuka (butuh aset efek).
- Foto/B-roll yang muncul di atas shot sesuai topik ucapan (butuh pustaka gambar).
- Potongan reaksi lawan bicara (cutaway saat tertawa/kaget) untuk rekaman lebar dua orang.

- Subtitle motion graphic penuh (Remotion). Catatan: butuh Node.js + Chromium, render lebih lambat,
  dan cek lisensi (gratis hanya untuk perusahaan kecil; cek ketentuan terbaru di situs Remotion).
- Musik latar.
- B-roll otomatis.
- Emoji otomatis.
- Auto-posting ke sosmed.
- Multi-user / login.
