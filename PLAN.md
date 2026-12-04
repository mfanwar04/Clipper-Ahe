# Clipper Hebat (dulu Clipper-Ahe) — Rencana Produk

Dokumen ini adalah hasil sesi "grill me" dan menjadi acuan pembangunan.
Keputusan tahap 2 (grill-me kedua, 2026-12-03) ada di **bagian 12** dan menggantikan bagian lain bila bertentangan.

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
- Semua proses dan render berjalan lokal. Web UI hanya dibuka dari laptop itu sendiri (`127.0.0.1`); **tidak ada akses dari HP/LAN** sampai ada server online (keputusan 2026-12-03, bagian 12).
- Harus jalan di spek rendah sampai tinggi: scan sistem + benchmark memilih pengaturan otomatis (bagian 12).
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

## 5. Editor klip (v1) — kini ikut tahap 2 (Kiriman B), lihat bagian 12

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
- **Bentuk aplikasi (keputusan pengguna 2026-12-03, opsi C "web app yang terasa seperti aplikasi"):** UI dibangun sebagai web app lokal (FastAPI + React), dibuka lewat **shortcut desktop berikon AHE** yang membuka **jendela sendiri** (mode aplikasi Edge/Chrome: tanpa bilah alamat/tab); jendela server disembunyikan. Akses dari HP/LAN **dibatalkan** (2026-12-03): tiap anggota tim memasang di laptopnya sendiri. Bukan `.exe` PyInstaller (2-3 GB, sering ditandai Defender/SmartScreen, update berat); yang dipakai adalah installer kecil Inno Setup di tahap 5 (bagian 12). **Diperbarui 2026-12-04 (#43, keputusan pemilik):** app dibuka di jendela sendiri lewat **pywebview (WebView2)** tanpa konsol dan tanpa Edge (`clipper app`); menutup saat antrian bekerja = tanya lanjut di latar (tray) / hentikan / batal; data bawaan di C dengan pilihan pindah ke drive lain dari Pengaturan; uninstall bertanya apakah data ikut dihapus.
- Tombol **Update app** (mengunduh versi terbaru dari repo GitHub publik) dan **Update yt-dlp**.

## 9. Urutan pembangunan

1. Pipeline inti: transkripsi → pilih klip → potong → reframe → subtitle (bisa dites).
2. UI dasar: upload, **koreksi transkrip** (bagian 3 butir 2), daftar kandidat, **daftar permintaan klip** (tempel teks berisi nama, rentang menit, dan judul per klip; salah ketik waktu dibetulkan, entri ganda dibuang, judul dipakai apa adanya, klip ditambahkan ke video yang sudah ditranskripsi; logikanya sudah ada di `clipper/requests.py` + `klip-permintaan.bat`, web app tinggal membuat halamannya), render.
3. Editor: timeline + waveform, trim, edit subtitle. **Dipindah ke tahap 2** (Kiriman B, bagian 12).
4. Pengaturan lengkap, preset, dan export.
5. Installer `ClipperHebat-Setup.exe` (Inno Setup) + shortcut desktop + Uninstall. (Update satu klik sudah dibuat di tahap 2.)

Tahap 2 diserahkan dua kali (bagian 12): **Kiriman A** = semua alur sampai hasil + koreksi transkrip (manual/AI) + sistem dasar (scan & benchmark, antrian, notifikasi, pemakaian AI, update satu klik, dua bahasa, profil brand). **Kiriman B** = editor klip + versi render.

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
- Akses dari HP / dari luar kantor (butuh server online).

## 12. Keputusan tahap 2 (grill-me, 2026-12-03)

Acuan tampilan: mockup v2 `frontend/mockup/index.html` (dibuka lewat `lihat-mockup.bat`).

### Bentuk & pemakai
- Nama app: **Clipper Hebat**. Kode terbuka di GitHub; dipakai pemilik + tim internal. **Satu pengguna per laptop**, tiap anggota tim memasang di laptopnya sendiri; proyek tidak dibagi antar-laptop (klip dibagikan lewat Drive/WhatsApp).
- Tanpa login, hanya bisa dibuka dari laptop itu sendiri. Akses dari HP baru dibuat bila kelak ada server online.
- Hal khusus AHE (kamus koreksi, warna stroke judul, logo, nama brand dalam prompt AI) dikumpulkan di **Pengaturan > Profil brand**; bawaan tetap AHE.
- **Dua bahasa tampilan: English (UK) dan Bahasa Indonesia**; bawaan mengikuti bahasa Windows, bisa diganti. Terpisah dari bahasa caption/hashtag hasil AI. README/panduan juga dua bahasa.
- Tanpa alur persetujuan. Status klip sederhana: draf -> jadi -> sudah diposting.
- Proyek lama (format `data/projects/<id>/`) wajib langsung terbuka tanpa diproses ulang.

### Alur kerja
- Sumber video: **file lokal jalur utama**, link YouTube cadangan.
- **Koreksi transkrip, dua cara:** manual (klik kata, cari & ganti) atau **dibantu AI**. AI memakai **kamus dulu, baru pengetahuannya sendiri** (konteks kalimat, nama, istilah, angka), menghasilkan **usulan** (mis. "buka akhir" -> "buka AHE", 2 tempat) yang wajib disetujui per usulan atau "terima semua"; tidak ada perubahan tanpa persetujuan. Kata baru yang diterima ditawarkan masuk kamus. Waktu per kata tetap.
  - Transkripsi menyimpan **probabilitas per kata** dari Whisper untuk menandai kata yang diragukan (hanya transkrip baru; transkrip lama tidak diulang).
  - Tombol **"Dengarkan ulang bagian ini"**: transkripsi ulang potongan pendek dengan model terbaik + kamus (lokal, gratis).
- **Pilih klip:** 4 cara (Otomatis, Arahan, Manual, Daftar permintaan); pengguna memilih sendiri, tidak ada yang diutamakan.
- **Daftar permintaan:** tabel isian (Mulai | Selesai | Judul) + tombol "Salin template" untuk tim, terisi nama dan durasi video, format waktu **00:00:00** (jam:menit:detik):
  ```
  VIDEO: <judul video> (durasi 00:16:30)

  MENIT: 00:00:00 - 00:00:00
  JUDUL:
  ```
  Nomor klip otomatis; blok 00:00:00 diabaikan; teks lama yang tidak rapi tetap dibaca (`clipper/requests.py`).
- **Review:** kontrol per klip: buat ulang judul & teaser hanya klip itu, tanpa teaser, render ulang.
- **Editor klip ikut tahap 2:** timeline gelombang suara, garis awal/akhir bisa ditarik (menempel ke batas kata), +-0,5 dtk, blok teks -> rentang klip / potongan teaser (teaser dari dalam klip ditolak), kamera per bagian. "Teks judul di video" (`hook`) dan "Judul postingan" (`title`) dipisah.
- **Versi render:** tiap render ulang = versi baru (v1, v2, ...) dengan pratinjau, jam, dan ringkasan perubahan; "Pakai versi ini", "Pakai ini, hapus versi lain"; maksimal 5 versi (bisa diatur), yang tertua dibuang.

### Sistem
- **Scan sistem + benchmark** saat pertama dibuka (3-5 menit, dengan progres standar; bisa diulang dari Pengaturan): CPU, RAM, GPU/VRAM, kecepatan & sisa disk, FFmpeg, kunci API; tes nyata transkripsi 30 dtk dengan 2-3 model dan render 5 dtk GPU vs CPU. Hasilnya memilih pengaturan tercepat dengan kualitas maksimal (model Whisper, encoder, fps analisis, dll.); bisa diubah manual. Spek minimal: Windows 10/11 64-bit, RAM 8 GB, ruang kosong 15 GB. Tanpa GPU: peringatan + saran transkripsi lewat API.
- Antrian satu per satu, bisa dibatalkan dan dicoba lagi; progres standar (persen, berjalan, sisa, jam selesai). Pesan gagal selalu memberi jalan keluar (lihat menu "Simulasi" di mockup).
- **Notifikasi Windows + bunyi** saat transkripsi/AI/render selesai atau gagal (bisa dimatikan).
- **Pemakaian AI:** dicatat per panggilan (tanggal, proyek, jenis, model, token masuk/keluar, lama, perkiraan biaya USD dan Rp), total per bulan dan per proyek, unduh CSV. **Kurs USD->IDR diperbarui otomatis harian** dari layanan kurs gratis (tanpa mengirim data pengguna; offline = kurs terakhir dengan tanggalnya). Daftar harga per model dibawa app (diperbarui lewat update) dan bisa diubah.
- Ruang disk: tidak ada penghapusan otomatis; peringatan bila sisa < 10 GB + tawaran hapus video sumber proyek lama (klip aman).
- **Update:** tombol satu klik di app: unduh rilis, tutup, timpa file app (data proyek, kunci API, pengaturan tidak disentuh), pasang library baru bila perlu, buka lagi. Hanya dari rilis. Installer `.exe` di tahap 5. `.bat` yang tersisa setelah web app stabil: `setup`, `buka-clipper`, `update-app`.

### Pengembangan, pelacakan, dan pengaman (agar fitur lama tidak rusak)
1. **GitHub Issues** sebagai satu-satunya catatan bug/fitur/ide: formulir laporan bug berbahasa Indonesia, label (`bug`, `fitur`, `ide`, `penting`), dikelompokkan per rencana rilis. Setiap commit/PR menyebut nomor issue. "Apa yang baru" di app dibuat dari issue yang selesai. Tombol **"Laporkan masalah"** di app membuat zip (log + info klip, tanpa video dan kunci API).
2. **Tes otomatis:** tes mesin (pytest) + tes web app + **tes alur penuh** (upload video pendek -> transkrip -> pilih klip -> render -> cek hasil), dijalankan otomatis di **GitHub Actions (Windows)** pada setiap PR. Tanpa GPU dan dengan AI disimulasikan; karena itu ada **daftar uji rilis** ±10 menit di laptop pemilik (GPU, AI asli, YouTube, video nyata). Setiap bug yang diperbaiki mendapat tes baru. Video untuk tes di GitHub adalah **video buatan** (tanpa orang asli); video asli tidak pernah masuk repo.
3. **Jalur rilis:** `main` = stabil. Setiap perubahan di cabang sendiri per issue -> **pull request** dengan tes otomatis -> **Claude yang menekan Merge** setelah tes lokal dan tes GitHub lulus (diubah 2026-12-04 atas permintaan pemilik; sebelumnya pemilik yang menekan Merge). Menerbitkan rilis tetap atas persetujuan pemilik. Dua saluran update: **beta** (laptop pemilik) dan **stabil** (tim; naik setelah beberapa hari dipakai tanpa masalah). Tombol **"Kembali ke versi sebelumnya"**.
4. **Data aman saat update:** proyek dan pengaturan bernomor versi; sebelum format diubah, app membuat cadangan otomatis. Fitur berisiko dipasang di balik tombol "Eksperimen" (mati secara bawaan). Log harian. `HANDOFF.md`/`PLAN.md`/`CLAUDE.md` tetap jadi catatan antar-sesi Claude.

### Urutan
- **Kiriman A:** semua alur sampai hasil + koreksi transkrip (manual & AI) + sistem dasar (scan & benchmark, antrian, notifikasi, pemakaian AI, update satu klik + saluran beta/stabil + kembali ke versi lama, dua bahasa, profil brand, laporkan masalah) + fondasi pengaman (Issues, tes, Actions).
- **Kiriman B:** editor klip + versi render.

### Risiko yang diterima
1. Pekerjaan besar: Kiriman A butuh beberapa sesi.
2. Laptop tanpa GPU tetap lambat untuk transkripsi lokal; benchmark menyarankan API (berbayar kecil).
3. Diarisasi suara dan kualitas teaser belum tervalidasi di video lain (masalah mesin, akan terlihat di app).
4. YouTube bisa rusak sewaktu-waktu (jalur cadangan).
5. Installer tanpa sertifikat memunculkan peringatan Windows "More info -> Run anyway".
6. Koreksi AI bisa salah; karena itu setiap usulan wajib disetujui.
