# Clipper-Ahe

Clipper otomatis: video panjang (podcast, live, YouTube) → klip vertikal 30–90 detik
untuk TikTok, Reels, dan Shorts. Rencana lengkap ada di [PLAN.md](PLAN.md).

> **Status: Tahap 2 dimulai.** Tampilan web **Clipper Hebat** sudah bisa dicoba: klik dua kali
> **`buka-clipper.bat`** (setelah `setup.bat`). Jendela hitam = server (biarkan terbuka); jendela app
> terbuka sendiri. Semua di laptop ini saja. File `.bat` lama tetap bisa dipakai.

## Cara memasang (Windows, disarankan)

1. Buka halaman **Releases** repo ini di GitHub, unduh **`ClipperHebat-Setup.exe`** dari rilis terbaru.
2. Klik dua kali. Windows bisa memperingatkan "Windows protected your PC" (installer tidak bersertifikat):
   klik **More info → Run anyway**. Tidak perlu admin.
3. Pilih folder pemasangan. Bawaannya di drive C:; pilih drive lain (mis. `D:\ClipperHebat`) bila C: hampir
   penuh. Butuh ±1 GB (laptop tanpa GPU NVIDIA) sampai ±3,5 GB (dengan GPU NVIDIA).
4. Installer mengunduh Python, library dan FFmpeg (5–30 menit, tergantung internet), lengkap dengan persen,
   sisa waktu dan jam selesai. Gagal karena internet putus = tekan **Coba lagi**.
5. Buka **Clipper Hebat** dari ikon di Desktop atau Start Menu, lalu isi API key di Pengaturan > AI.

Update berikutnya cukup dari app (Pengaturan > Update app). Menghapus app: Settings Windows > Apps >
Clipper Hebat > Uninstall; Anda ditanya apakah proyek & pengaturan ikut dihapus (bawaannya tidak).

## Cara mencoba dari kode (Windows, cara lama)

Untuk folder yang dipasang dengan `setup.bat`, `buat-shortcut.bat` membuat ikon Desktop + Start Menu yang sama.

1. **Unduh proyek ini.** Di halaman GitHub repo, klik **Code → Download ZIP**, lalu ekstrak
   ke folder yang mudah, misalnya `D:\ClipperAhe`.
2. **Klik dua kali `setup.bat`.** Langkah ini cukup sekali saja. Unduhannya sekitar 2–3 GB
   (Python, library AI, FFmpeg), jadi pastikan internet stabil.
   Di akhir proses, akan muncul hasil cek sistem; `h264_nvenc : OK` berarti GPU siap dipakai.
3. **Klik dua kali `atur-api-key.bat`**, pilih provider AI, lalu tempel API key-mu.
   - Belum punya kartu kredit? Pilih **Gemini**. API key gratisnya bisa dibuat di Google AI Studio.
4. **Drag-and-drop video ke `proses-video.bat`** (atau klik dua kali lalu tempel link YouTube).
   Pilih mode: Auto, Arahan, atau Manual. Setelah selesai, folder hasil klip akan terbuka otomatis.

Catatan: proses pertama kali akan mengunduh model Whisper (~1,5 GB), jadi lebih lama.

File `.bat` lain:

| File | Gunanya |
|---|---|
| `buka-clipper.bat` | Buka web app Clipper Hebat (video baru, pilih klip, review, render, pengaturan, antrian). |
| `buat-shortcut.bat` | Buat ikon Clipper Hebat di Desktop dan Start Menu (folder yang dipasang dengan `setup.bat`). |
| `pilih-ulang.bat` | AI memilih ulang klip dari proyek terakhir, lalu render. Tanpa transkripsi ulang. |
| `render-ulang.bat` | Render ulang klip proyek terakhir dengan pengaturan terbaru. Tanpa AI (gratis). |
| `bandingkan-transisi.bat` | Render 1 klip dengan 3 gaya transisi hook (dip, flash, cut) untuk dipilih. |
| `update-app.bat` | Perbarui Clipper Hebat ke rilis terbaru, atau kembali ke versi sebelumnya (menu). Di web app: **Pengaturan > Update app**. Data, video, pengaturan, kunci API tidak disentuh. |
| `update-ytdlp.bat` | Perbarui pengunduh YouTube (yt-dlp). Jalankan jika unduhan link gagal. |
| `bersihkan.bat` | Hapus hasil generate untuk menghemat ruang (pilih: klip saja, proyek lama, atau semua). Model, pengaturan, dan API key aman. |
| `kirim-data.bat` | Kumpulkan data diagnosis proyek terakhir jadi satu ZIP kecil (tanpa video dan API key). |
| `tes-gpu.bat` | Tes kecepatan transkripsi di GPU/CPU. |
| `tes-transkripsi.bat` | Transkripsi dengan tampilan detail (untuk mencari masalah). |

Gaya pembuka meniru video acuan (`dr_tirta.mp4`):
**teaser** (montase 1–3 potongan ucapan pendek dari bagian lain video, potong cepat dengan zoom pelan)
→ kilatan putih → **JUDUL besar** di tengah (kapital putih, garis tepi merah) → klip dari awal.
Tidak ada kalimat yang terdengar dua kali. Teaser dipilih tiga tahap (penyusun AI, validator, dan
"juri dingin" tanpa konteks; skor < 7 berarti judul saja). Untuk 2 orang, tata letak otomatis:
satu orang di layar saat bicara panjang, atas-bawah saat saling sahut. Subtitle dan judul selalu
ditempatkan di area yang tidak menutupi wajah.

Semua data (proyek, klip, pengaturan, API key) disimpan di folder `data\`, hanya di laptopmu.

## Struktur kode

```
backend/clipper/
  transcribe/   transkripsi: faster-whisper lokal, OpenAI, Groq
  select/       pemilihan klip: mode Auto/Arahan/Manual, LLM Anthropic/OpenAI/Gemini
  reframe.py    deteksi wajah (YuNet) + pembicara aktif (MediaPipe), rencana crop
  subtitles/    mesin subtitle (v1: ASS animasi, 5 template)
  render.py     render FFmpeg (NVENC jika ada), watermark, opsi export
  pipeline.py   alur proyek: sumber → transkrip → kandidat → render
  cli.py        perintah `clipper` (dipakai file .bat)
```

Untuk pengembang: `cd backend && uv sync --extra dev && uv run pytest`.

## Lisensi aset pihak ketiga

- Font Poppins, Anton, Bebas Neue: SIL Open Font License (lihat `backend/clipper/assets/fonts/OFL-*.txt`).
- Model YuNet (OpenCV Zoo): MIT (lihat `backend/clipper/assets/models/LICENSE-yunet.txt`).
- Model MediaPipe Face Landmarker: Apache 2.0.

## Cek akurasi sorotan 2 orang (opsional)
1. Jalankan `label-pembicara.bat`. Halaman web terbuka; tonton klip 2 orang dan tekan **A** (orang kiri bicara), **L** (orang kanan), **S** (tidak ada) setiap kali pembicara berganti. Spasi = putar/jeda, Backspace = batalkan tekan terakhir.
2. Klik **Salin semua hasil** lalu tempel ke chat Claude (cukup 3-4 klip). Teks itu dipakai untuk menghitung akurasi dan menyetel deteksi.
