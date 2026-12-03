# HANDOFF — status proyek untuk sesi berikutnya

Terakhir diperbarui: 2026-12-03 (sesi ke-4, berjalan). Cabang kerja: `claude/magical-fermat-wsq4xo` (belum di-merge ke `main`, belum ada PR; jangan buat PR kecuali pengguna meminta).
Baca juga: `CLAUDE.md` (cara kerja dan arsitektur), `PLAN.md` (keputusan produk yang sudah disepakati), `README.md` (cara pakai untuk pengguna).

## Cara memulai sesi baru
Kalimat pembuka yang disarankan untuk pengguna: *"Lanjutkan di cabang claude/magical-fermat-wsq4xo. Baca HANDOFF.md dan CLAUDE.md dulu."*
Jika sesi baru dimulai dari `main`, ia hanya akan melihat commit awal: pindah dulu dengan `git fetch origin claude/magical-fermat-wsq4xo && git checkout claude/magical-fermat-wsq4xo`.
Pull request ke `main`: sudah dijelaskan fungsinya, tetapi **belum diminta dibuat**. Buat hanya jika diminta, lalu pengguna sendiri yang menekan Merge.

## Konteks singkat
App lokal Windows untuk membuat klip vertikal dari video panjang. Pengguna adalah CMO AHE (bimbel), **bukan programmer**, bekerja lewat file `.bat` dan screenshot. Laptop: Windows 11, GTX 1650 4 GB, RAM 16 GB, folder aplikasi `D:\Clipper-Ahe-claude-magical-fermat-wsq4xo`.

**Alur kerja (SELESAI sesi ke-3):** folder aplikasi itu kini **repo git** pada cabang ini (Git dipasang lewat winget; `.git` dicangkokkan ke folder lama sehingga `data\`, `.venv`, video tetap utuh). Tidak ada lagi unduh ZIP/tempel manual: sesi Claude Code lokal mengedit, commit, dan pengguna menekan **Push origin di GitHub Desktop** (login GitHub Desktop tidak dipakai Git di terminal, jadi `git push` dari sesi gagal "terminal prompts disabled"; commit identitas generik `Clipper-Ahe <clipper-ahe@users.noreply.github.com>`, hanya di repo ini). `update-app.bat` = `git pull --ff-only` untuk laptop lain. Jangan buat PR kecuali diminta.

**Preferensi pengguna: selalu beri ETA** (waktu berjalan, perkiraan total, jam selesai, tanda "masih jalan" mis. CPU naik, dan jalan keluar bila molor) saat melaporkan langkah panjang; analisis suara kini menampilkan persen + sisa waktu sendiri.

## Status per tahap (PLAN.md bagian 9)
- **Tahap 1 (pipeline inti): selesai dan dipakai pengguna.** Transkripsi, pemilihan klip (Auto/Arahan/Manual), reframe, subtitle, render, export.
- **Tahap 2 (UI web FastAPI + React): dimulai sesi ke-5 dengan mockup.** `frontend/mockup/index.html` (satu file HTML statis, data contoh dari proyek Pak Giyas, tombol hanya simulasi): Beranda (video baru: file/link YouTube, proyek terakhir), Proyek, detail proyek dengan 4 langkah (Transkrip = koreksi kata + cari-ganti + kamus, kata yang Whisper ragukan bergaris kuning; Pilih klip = Otomatis/Arahan/Manual/Daftar permintaan dengan pemeriksaan daftar; Review klip = kartu 9:16 dengan judul, skor, teaser + catatan juri, trim +-0,5 dtk, pilih/buang, pratinjau; Hasil = salin caption/hashtag, unduh, buka folder), Pengaturan (AI & kunci API, Judul & teaser dengan warna stroke, Subtitle, Export, Aplikasi: update app/yt-dlp, tes GPU, bersihkan), panel Antrian satu-per-satu dengan format progres CLI. Responsif (sidebar di laptop, navigasi bawah di HP). **Menunggu persetujuan/masukan pengguna** sebelum membangun FastAPI + React.
- Tahap 3 (editor + timeline waveform), 4 (pengaturan/preset/export lengkap di UI), 5 (installer + tombol update app): belum.

## Perubahan sesi ke-4 (2026-12-03)
1. **Hasil render-ulang Bikin Podcast (butir 1):** analisis suara seluruh video 50:30 = **±26 menit** dan memecah suara jadi **48 "orang"** (ambang 0,5 terlalu ketat untuk video ini). Tidak ada klip utama 2 orang; satu-satunya bagian 2 orang = potongan teaser ke-2 clip01 (3 dtk). Pengguna: "udah keren".
2. **Efek suara + kilatan** (`clipper/sfx.py`, disintesis numpy, tanpa file luar; pengguna memilih "buatan app"): whoosh di kilatan, hit saat judul muncul, swish antar-potongan teaser; `hook.sfx`, `hook.sfx_volume` (1,0), `hook.flash_duration` (0,3 dtk, putih penuh lalu memudar). Judul jatuh dari 125% ke 100%. Pengguna: "udah pas".
3. **Teaser membeku diperbaiki:** sumber 25 fps di output 30 fps membuat `zoompan` kehabisan frame (±0,5 dtk diam di akhir tiap potongan teaser; pengguna: "patah, kagok"). Kini `fps` + skala 2x sebelum `zoompan`; 0 frame beku. Pengguna: "sudah mulus".
4. **Prompt teaser (butir 2):** teaser = pertanyaan yang dijawab klip; satu potongan hanya untuk satu klip (juga dicek kode, klip dengan teaser terbaik memilih duluan); nama host boleh (keputusan pengguna) tapi makna tidak boleh bergantung pada "dia/itu/kita"; juri tidak menghukum salah eja transkrip (pengguna setuju). **Belum diuji dengan LLM nyata** (perlu `pilih-ulang.bat`).
5. **Analisis suara hanya rentang 2 orang (butir 4, dikerjakan sebelum butir 3 atas keputusan pengguna):** tiap klip/potongan 2 orang = jendela (rentang ± 5 dtk), dipaksa 2 suara, disimpan di `diarization.json` (`windows`); berkas lama seluruh-video diabaikan dan diganti. clip01: jendela 13 dtk selesai **2 dtk** (vs 26 menit), pilihan pembicara sama dengan cara lama. **Belum divalidasi dengan label** (butir 3). Cadangan hasil lama seluruh video tidak disimpan di repo.
6. **Keputusan tahap 2:** koreksi transkrip di web app setelah transkripsi, sinkron dengan timestamp kata sebelum jadi subtitle (PLAN.md bagian 3). Kamus koreksi "pelak"->"plak" ditunda ke fitur itu.
7. **Keputusan bentuk tahap 2: opsi C** (web app lokal + shortcut desktop yang membuka jendela sendiri; lihat PLAN.md bagian 8). Fitur "daftar permintaan klip" (format request Pak Giyas) sudah dibuat sebagai `klip-permintaan.bat` (butir 11), nanti jadi halaman di web app (PLAN bagian 9). Pengguna akan selalu memasukkan video **tanpa subtitle bawaan** (video Pak Giyas yang bersubtitle hanya untuk uji).
7b. Tes: 93 lulus (`tests/test_sfx.py`, `tests/test_render.py` baru).
8. **Tantang-diri (permintaan pengguna):** diuji jendela suara 1,2 dtk/3 dtk/hening/90 dtk (tak ada yang gagal; 90 dtk = 15 dtk). Diperbaiki: (a) jendela yang hanya berisi orang kanan tidak lagi dipaksa jadi "kiri" (`MIN_LEFT_MOUTH`); (b) volume SFX mengikuti kerasnya suara bicara tiap video (acuan -18 dBFS = level yang disetujui; video pelan tidak dikagetkan efek); (c) output 4K tidak di-upscale 2x sebelum zoom (terlalu berat); (d) `clipper diarize` kini diagnostik ke `diarization-full.json`, tidak menimpa cache render. (e) **normalisasi loudness -14 LUFS** (disetujui pengguna; `export.loudness_target`, 0 = mati): penguatan tetap dari pengukuran rentang sumber, puncak dibatasi -1 dBFS; clip01/clip06 terukur -14,0 LUFS, puncak -0,8/-0,9 dBFS (sebelumnya puncak 0,0 = berisiko pecah). Pengukurannya <1 dtk per klip. Juga diperbaiki: `alimiter` FFmpeg secara bawaan menaikkan volume sendiri (`level`) dan menggeser audio 5 ms.
9. **Progres standar (permintaan pengguna):** semua langkah panjang menampilkan persen, waktu berjalan, sisa waktu, dan jam selesai sampai detik (`clipper/progress.py`), termasuk analisis wajah (dulu tanpa progres), render, transkripsi, analisis suara, menunggu AI (persen perkiraan `~` dari durasi yang dipelajari di `data/timings.json`), dan total semua klip. Diuji di 2 klip: perkiraan jam selesai meleset kurang dari 5 detik.
11. **Daftar permintaan klip** (permintaan pengguna, dikerjakan sebelum tahap 2): `klip-permintaan.bat` membuka Notepad (`data\permintaan.txt`), pengguna menempel daftar dari tim (nama, menit, judul), memilih proyek, lalu klip dibuat dan dirender. Judul tim dipakai apa adanya; AI membuat caption, hashtag, teaser. Diuji nyata di video Pak Giyas: 4 permintaan (1 ganda dilewati, `10-15` dibaca 10:15), clip10-13 selesai dalam 1:07 (AI) + 1:54 (render). Rentang disesuaikan ke batas kalimat (clip11 diminta 09:54-10:15, dipakai 09:47-10:11) dan ini dilaporkan di layar. Nanti jadi halaman di web app.
10. Catatan teknis: `Path.write_text` di Windows menulis CRLF; tiga commit sempat mengubah `pipeline.py`/`render.py`/`hooks.py` ke CRLF lalu dikembalikan ke LF. Pakai `write_bytes` atau Edit untuk berkas `.py`.

## Perubahan sesi ke-3 (2026-12-03)
1. **Pemilihan proyek:** `label-speaker`, `check-speaker`, `diarize` punya `--project <nama/sebagian nama>`; tanpa itu muncul menu bernomor (Enter = proyek terbaru yang punya klip). `label-pembicara.bat` memakainya. Halaman label bisa di-seek manual (klik bar, tombol ±0,2/1/5 dtk, `,` `.`; saat dijeda A/L/S mencatat tepat di posisi itu).
2. **Deteksi pembicara = diarisasi suara** (`clipper/diarize.py`, sherpa-onnx tanpa PyTorch; pyannote-segmentation-3.0 + embedding 3D-Speaker; model ±47 MB diunduh sekali ke `data/models/diarization`, jalur unduh `ensure_models`). Pengukuran dengan label manual 7 klip Bu Wiji (1572 sampel; 86% label "kiri", jadi "selalu kiri" = 86%): gerak-mulut lama 87%, mulut-saja (`CLIPPER_SPEAKER_SIGNAL=motion`, eksperimen, tidak dipakai) 76%, **suara 99%** (clip04 100%, clip07 92–94% = satu-satunya dua klip dengan pergantian; render ulang dengan kode baru 93%/94%). `Voice` (pipeline `_voice_at` -> `reframe._plan_switch`) menganalisis seluruh video sekali saat klip 2 orang pertama dirender, cache `diarization.json` (+ statistik pemetaan id->sisi dari rata-rata `mouth` kiri); jatuh kembali ke gerak mulut bila gagal; matikan lewat `reframe.use_voice=false`. **Kecepatan:** 13 menit video ±5 menit (1 thread); video 50 menit: versi tanpa progres macet >30 menit (dibatalkan), versi dengan progres callback menunjukkan 29% / sisa ±9 menit setelah beberapa menit. Jika masih lambat: analisis hanya rentang klip (belum dibuat).
3. **Judul gaya headline:** `hook.font="Anton"`, `font_size=165`, wrap ±85% lebar, stroke 10, tanpa bold, pita bebas-wajah `half=0.16`. Diverifikasi dengan frame render (3 baris besar).
4. **Subtitle tidak bertumpuk judul:** `hook.hide_subtitles=True` (kata dalam rentang judul dibuang, seperti video acuan).
5. **Teaser:** ambang juri `hook.min_score` 7 -> 5 dan `hook.always_teaser=True` (bila tak ada yang lolos, pakai kandidat bertepotongan terbaik; catatan `hook_note` "teaser dipaksa, juri hanya X/10"). Penyebab teaser hilang di video Bikin Podcast: juri memberi 7/10 pada opsi "tanpa teaser", kandidat bertepotongan lebih rendah (4–6/10, alasan: salah dengar "pelak", rujukan "Mas Radit" tanpa konteks, potongan menggantung). **Belum diuji dengan pengguna**: setelah `pilih-ulang.bat`, 10 klip mendapat teaser dengan juri 5–6/10 (layar pengguna); kualitasnya perlu dinilai.
6. **`.ass` dipindah ke `clips/_ass/`:** pemutar (VLC/MPC) memuat otomatis subtitle sebelah `.mp4` dan menumpuknya di atas teks yang sudah dibakar dengan font pengganti (tampilan ganda yang dikeluhkan pengguna). `bundle` ikut menyertakan `_ass`.
7. Tes: 73 lulus (`tests/test_diarize.py` baru, tes placement/hooks diperbarui; pytest dipasang di venv lewat `uv pip install pytest`).

## State data lokal (saat sesi berakhir)
- `data/projects/` hanya berisi `20261203-092746-bikin-podcast-sekalian-konsultasi-wscbmca-dba` (video 50:30 "Bikin Podcast Sekalian Konsultasi", 10 klip, mode Arahan "cari yang pembicaraannya banyak berbalas antara host dan narasumber"; teaser dari juri 5–6/10). Render-ulang selesai 11:26 (sesi ke-4); clip01 dan clip06 dirender lagi dengan SFX, clip01 juga dengan diarisasi per jendela; 8 klip lain masih tanpa SFX. **Video ini sebagian besar satu orang di layar** (sudah disunting multi-kamera: `mode track`), jadi tidak cocok untuk validasi pembicara, tetapi analisis suara dipicu oleh setidaknya satu klip 2 orang.
- Proyek Bu Wiji (`20261202-143916-...`), video GTA, folder `tools/`, `source.mp4` Bu Wiji dan `labels.txt`/`reframe.json`-nya **sudah tidak ada di disk** (kemungkinan dibersihkan pengguna; tidak diketahui kapan). FFmpeg kini dari winget (`...Gyan.FFmpeg...\bin`), `data/models/diarization` terunduh ulang. Label manual yang dikirim pengguna (salinan untuk catatan):
  `clip01: kiri 630.96-641.24; kiri 641.24-705.76 | clip02: kiri 292.21-378.26 | clip03: kiri 428.64-492.44 | clip04: kiri 113.32-135.76; kanan 135.76-164.85; kiri 164.85-193.92 | clip05: kiri 496.62-551.44 | clip06: kiri 198.04-253.66 | clip07: kiri 563.18-588.29; kanan 588.29-592.26; kiri 592.26-593.10; kanan 593.10-595.32; kiri 595.32-596.12; kanan 596.12-600.11; kiri 600.11-600.58; kanan 600.58-608.26` (waktu sumber, video Bu Wiji). Tanpa video/`reframe.json`-nya label ini tidak bisa diputar ulang.

## Terbukti vs belum
Terbukti di laptop pengguna: `setup.bat`, Whisper di GPU (video 13 menit ±81 dtk; video 50:30 ±375 dtk), `proses-video.bat`/Arahan dengan Claude, `pilih-ulang.bat`, render klip, judul headline, subtitle tersembunyi saat judul, `tes-gpu.bat`, `tes-transkripsi.bat`, diarisasi suara pada video Bu Wiji (99% vs label).
**Belum teruji dengan data nyata:**
1. **Diarisasi suara di video lain** (ambang 0,5 default tidak disetel; hanya 2 klip pergantian; model embedding 3D-Speaker berbahasa Mandarin dipakai untuk bahasa Indonesia, hasilnya baik di Bu Wiji). Butuh video 2 orang terlihat bersamaan + label baru.
2. **Kecepatan analisis suara video panjang** (50 menit) dan dampaknya ke pengguna.
3. Kualitas teaser paksa (juri 5–6/10) dan prompt di `select/hooks.py`.
4. Unduhan YouTube lewat yt-dlp (kemungkinan perlu runtime JS deno), NVENC (`h264_nvenc`), hasil `check`.

## Masukan pengguna yang masih relevan
- Referensi gaya: `dr_tirta.mp4`: pembuka montase cepat 1–2,5 dtk (pembicara + reaksi, B-roll, kilatan putih), judul besar headline di tengah, lalu percakapan; split atas-bawah saat saling sahut; tanpa subtitle kata per kata; kalimat pembuka tidak diulang. Struktur yang pengguna minta: **teaser pembahasan dengan hook -> lanjut full context, dalam satu video** (sudah ada, lihat Teaser).
- Kata brand "AHE" salah dengar; ada kamus koreksi `TranscriptionSettings.replacements`.
- Subtitle tetap ada tapi bisa dimatikan; warna stroke judul bisa diganti (tanya kode warna AHE, saat ini merah `#E53935`); semua opsi export ala CapCut; UI wajib responsif dan mudah (pakai skill desain UI/UX saat tahap 2).
- Pengguna memilih "campuran otomatis" untuk 2 orang; B-roll, kertas sobek, potongan reaksi ditunda ke v2 (`PLAN.md` bagian 11).

## Menunggu dari pengguna
1. **Tekan Push origin di GitHub Desktop** (commit sesi ke-4).
2. Jalankan `pilih-ulang.bat` lalu `render-ulang.bat` di Bikin Podcast untuk menilai teaser dengan prompt baru (biaya API kecil).
3. Video lain dengan **dua orang terlihat bersamaan** (kamera lebar) + label lewat `label-pembicara.bat` untuk validasi diarisasi per jendela (butir 3).
4. Isi ucapan 8 detik pertama `dr_tirta.mp4` (opsional) dan warna brand AHE untuk garis tepi judul.

## Langkah berikutnya yang disarankan
1. Nilai teaser hasil prompt baru bersama pengguna (`candidates.json`: `hook_note`, tidak ada potongan yang dipakai dua klip).
2. Validasi diarisasi per jendela di video berlabel: `check-speaker` vs baseline "selalu kiri"; bila jendela pendek (teaser 3 dtk) dengan satu suara terpecah jadi 2, pertimbangkan `num_clusters=-1` + ambang untuk jendela < 20 dtk.
3. Mulai **tahap 2**: backend FastAPI (job queue satu per satu, upload/link, progres + ETA, **koreksi transkrip**, kandidat, render, putar klip) + frontend React (Node v24 / npm 11 sudah ada di laptop). Tidak ada skill UI/UX yang ditemukan; mulai dengan **mockup yang bisa diklik untuk disetujui pengguna** (opsi C, PLAN.md bagian 8), lalu bangun. Halaman daftar permintaan klip memakai `clipper.requests` yang sudah ada. `Project` di `pipeline.py` sudah memisahkan langkah.
4. Tahap 5: tombol "Update app" (`git pull`) dan "Update yt-dlp".

## Jebakan yang sudah pernah terjadi
- Lockfile `uv` harus punya wheel Windows untuk semua paket CUDA (`required-environments` di `pyproject.toml`); `sherpa-onnx` ditambahkan dan `uv lock` sukses.
- Jangan beri `faster-whisper` path file (PyAV 19 error); pakai array dari `load_wav_16k`.
- `settings.json` lama menyimpan semua nilai bawaan lama; sekarang hanya perubahan pengguna yang disimpan, dengan `version`.
- Path ber-kutip dari "Copy as path" menutup jendela `.bat`; semua `.bat` membuang kutip.
- Run pertama `proses-video.bat` pernah macet di transkripsi 26,5% (GPU 0%), penyebab tidak ditemukan; pengguna diminta tidak mengklik di dalam jendela konsol.
- Jika `render` menghasilkan nol klip karena video pendek (Shorts < 40 dtk), sarankan mode Manual.
- `_latest_project()` memilih proyek dengan nama folder terbesar; proyek baru yang kosong menyembunyikan proyek lama. `label-speaker`/`check-speaker`/`diarize` kini memakai `_pick_project`.
- **Tampilan judul ganda di pemutar** = `.ass` di sebelah `.mp4` dimuat otomatis pemutar (sekarang di `clips/_ass/`).
- Bacaan `jawOpen` MediaPipe orang di kanan terkunci ~0 di hampir semua klip 2 orang: jangan andalkan mulut untuk memilih pembicara (itulah alasan diarisasi).
- `git push` dari sesi Claude gagal (tanpa kredensial); push lewat GitHub Desktop. Perintah `git reset --hard` pernah diblokir pemeriksa izin: minta izin pengguna lebih dulu.
- Skill `find-skills` tidak menemukan apa pun di sandbox cloud; jaringan kemungkinan memblokir katalog.

## Kebersihan
Folder `data/`, `tools/`, video, dan `.venv` tidak di-commit (git-ignored). Pasang ulang bila perlu: `cd backend && uv sync --extra dev` (tes: `.venv\Scripts\python.exe -m pytest -q`).
