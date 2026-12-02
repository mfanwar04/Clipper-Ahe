# Clipper-Ahe

Clipper otomatis: video panjang (podcast, live, YouTube) → klip vertikal 30–90 detik
untuk TikTok, Reels, dan Shorts. Rencana lengkap ada di [PLAN.md](PLAN.md).

> **Status: Tahap 1 (pipeline inti).** Belum ada tampilan web; untuk sementara app dipakai lewat
> file `.bat`. Tampilan web dibuat di tahap 2.

## Cara mencoba (Windows)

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
| `pilih-ulang.bat` | AI memilih ulang klip dari proyek terakhir, lalu render. Tanpa transkripsi ulang. |
| `render-ulang.bat` | Render ulang klip proyek terakhir dengan pengaturan terbaru. Tanpa AI (gratis). |
| `tes-gpu.bat` | Tes kecepatan transkripsi di GPU/CPU. |
| `tes-transkripsi.bat` | Transkripsi dengan tampilan detail (untuk mencari masalah). |

Setiap klip diawali **hook "cold open"**: kalimat paling kuat dari dalam klip diputar dulu
(2–10 detik), lalu klip diputar dari awal ceritanya.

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
