# HANDOFF — status proyek untuk sesi berikutnya

Terakhir diperbarui: 2026-12-02 (akhir sesi ke-2). Cabang kerja: `claude/magical-fermat-wsq4xo` (belum di-merge ke `main`, belum ada PR; jangan buat PR kecuali pengguna meminta).
Baca juga: `CLAUDE.md` (cara kerja dan arsitektur), `PLAN.md` (keputusan produk yang sudah disepakati), `README.md` (cara pakai untuk pengguna).

## Cara memulai sesi baru
Kalimat pembuka yang disarankan untuk pengguna: *"Lanjutkan di cabang claude/magical-fermat-wsq4xo. Baca HANDOFF.md dan CLAUDE.md dulu."*
Jika sesi baru dimulai dari `main`, ia hanya akan melihat commit awal: pindah dulu dengan `git fetch origin claude/magical-fermat-wsq4xo && git checkout claude/magical-fermat-wsq4xo`.
Pengguna sempat bertanya soal pull request ke `main`: sudah dijelaskan fungsinya, tetapi **belum diminta dibuat**. Buat hanya jika diminta, lalu pengguna sendiri yang menekan Merge.

## Konteks singkat
App lokal Windows untuk membuat klip vertikal dari video panjang. Pengguna adalah CMO AHE (bimbel), **bukan programmer**, bekerja lewat file `.bat` dan screenshot. Laptop: Windows 11, GTX 1650 4 GB, RAM 16 GB, folder aplikasi `D:\Clipper-Ahe-claude-magical-fermat-wsq4xo`. Cara pengguna memperbarui kode: unduh ZIP cabang
`https://github.com/mfanwar04/clipper-ahe/archive/refs/heads/claude/magical-fermat-wsq4xo.zip`
lalu **timpa hanya folder `backend\clipper`** (dan taruh `.bat` baru di folder utama). Repo sudah public.
**Pengguna lelah download ZIP + copy-paste.** Alur yang disepakati untuk diusahakan: jalankan sesi Claude Code **lokal di PC pengguna** (Claude Desktop) pada folder hasil `git clone` repo, supaya edit dan `git push` terjadi di PC. Komputer pengguna terdaftar di Remote Control sebagai `Chief-Marketing-Officer` dengan folder `Claude` dan `App CLipper`, tetapi `list_computer_folders` menolaknya untuk sesi cloud (`not_available`; biasanya aplikasi Claude Desktop perlu diperbarui). Folder `D:\Clipper-Ahe-claude-magical-fermat-wsq4xo` adalah hasil unduh ZIP, **bukan repo git**, jadi `git pull` tidak jalan di sana. Opsi cadangan yang ditawarkan tapi belum dibuat: `update-app.bat` (`git pull`, butuh Git terpasang dan folder hasil `git clone`).

## Status per tahap (PLAN.md bagian 9)
- **Tahap 1 (pipeline inti): selesai dan dipakai pengguna.** Transkripsi, pemilihan klip (Auto/Arahan/Manual), reframe, subtitle, render, export. Lihat bagian "Terbukti" di bawah.
- **Tahap 2 (UI web FastAPI + React): BELUM dimulai.** Berikutnya.
- Tahap 3 (editor + timeline waveform), 4 (pengaturan/preset/export lengkap di UI), 5 (installer + tombol update app): belum.

## Terbukti vs belum
Terbukti di laptop pengguna: `setup.bat`, Whisper di GPU (`cuda int8_float16`, video 13 menit selesai ±81 dtk), `proses-video.bat`/Auto dengan Claude, render klip, `tes-gpu.bat`, `tes-transkripsi.bat`.
Terbukti hanya di sandbox (video uji + rekaman acuan): render teaser/judul/transisi, tata letak campuran, penempatan teks menghindari wajah, snapping ke pergantian adegan, `bersihkan`, `bundle`. 60 test lulus.
Terbukti pada data nyata (replay `reframe.json`): bacaan `jawOpen` orang di kanan terkunci ~0 pada semua klip 2 orang (MediaPipe gagal di wajah itu), sehingga sorotan hampir tidak pernah pindah. Perbaikan sudah di-push (lihat bagian sorotan di bawah) tetapi **akurasi sebenarnya belum diukur karena belum ada label manual**.
**Belum teruji dengan data nyata:**
1. Kualitas pilihan teaser dan judul oleh AI (prompt di `select/hooks.py`). Sandbox tidak punya kunci API.
2. Gaya baru (teaser montase + judul + layout campuran) belum dijalankan pengguna di video Bu Wiji.
3. Unduhan YouTube lewat yt-dlp (YouTube diblokir di sandbox; pengguna mengunduh manual). Kemungkinan perlu runtime JS (deno) untuk yt-dlp terbaru; belum diuji.
4. NVENC (`h264_nvenc`): hasil `check` di laptop pengguna belum pernah dilaporkan.

## Masukan pengguna yang masih relevan
- Referensi gaya: `dr_tirta.mp4` (Shorts vertikal). Pembuka = montase cepat 1–2,5 dtk (pembicara + reaksi, foto B-roll, kilatan putih, kertas sobek), judul besar kapital putih berstroke merah di tengah (±8,4–11 dtk), lalu percakapan; layar terbelah atas-bawah saat saling sahut; tanpa subtitle kata per kata; kalimat pembuka tidak diulang. Pengguna ingin hasil app seperti ini (penempatan hook, pemilihan hook, transisi).
- Nilai pengguna untuk klip video Bu Wiji (versi lama): clip01 7, clip02 8,5, clip03 7, clip04 9, clip05 5, clip06 6, clip07 6. Hook lama dianggap "aneh" saat transisi ke konteks penuh; clip04 membawa frame kartu pertanyaan (sudah diperbaiki lewat snapping ke cut).
- Sorotan 2 orang salah: **penyebab ditemukan** dari `reframe.json` clip01/02/03/04/07. Bacaan `jawOpen` MediaPipe untuk orang di kanan terkunci ~0,000 di semua klip (wajah kecil/miring gagal terbaca), sehingga sorotan hampir tidak pernah pindah (0 pergantian di 5 dari 6 bagian). Perbaikan (belum diuji di video nyata): `Face.motion` = gerak piksel area mulut; `merge_signals`/`pick_speakers` memakainya hanya untuk orang yang bacaan MediaPipe-nya mati (p95 < 0,03) dan menskalakannya ke orang yang hidup. Perlu dicek pengguna: jalankan `render-ulang.bat` lalu lihat apakah sorotan sekarang berpindah ke yang bicara; kirim `reframe.json` baru (kini memuat `motion`) bila masih salah. Putaran 2 (data `reframe.json` baru dengan `motion`): gerak dikurangi garis dasar orang itu, dan orang bermulut-mati hanya boleh menang saat lawannya diam; replay data nyata menurunkan kasus 'mulut kiri jelas terbuka tapi sorotan ke kanan' ke ~0% (kecuali clip01 657 ±18% dan clip03 429 ±25%, bagian 3 wajah/ambigu). Tanpa ground truth: minta pengguna menilai video hasil. Cadangan berikutnya: korelasi dengan energi audio.
- Kata brand "AHE" salah dengar (AAH/AH/AHI/AE); sudah ada kamus koreksi di `TranscriptionSettings.replacements`.
- Subtitle harus tetap ada tapi bisa dimatikan (keputusan 3), warna stroke judul bisa diganti (tanya kode warna AHE), semua opsi export ala CapCut, UI wajib responsif dan mudah (pakai skill desain UI/UX saat tahap 2).
- Keputusan pengguna: pilih opsi "campuran otomatis" untuk 2 orang; B-roll, kertas sobek, potongan reaksi ditunda ke v2 (sudah di `PLAN.md` bagian 11).

## Deteksi pembicara: diarisasi suara (sesi ke-3, 2026-12-03)
- Alur kerja: folder aplikasi kini repo git (cabang ini); `update-app.bat` = `git pull`. `label-pembicara`/`check-speaker`/`diarize` punya `--project` atau menu pilihan proyek.
- Label manual 7 klip Bu Wiji (`data/projects/<id>/labels.txt`, 1572 sampel; 86% label = "kiri", jadi "selalu kiri" sudah 86%): gerak-mulut kode lama 87%, mulut-saja (`CLIPPER_SPEAKER_SIGNAL=motion`, eksperimen) 76%, **diarisasi suara 99%** (klip bergantian: clip04 100%, clip07 92–94%). Render ulang clip04/07 dengan kode baru: 93%/94% pada rekaman `reframe.json`.
- Implementasi: `clipper/diarize.py` (sherpa-onnx, pyannote-segmentation-3.0 + embedding 3D-Speaker, CPU, model ±47 MB diunduh sekali ke `data/models/diarization`). `Voice` menganalisis seluruh video sekali (±5 menit/13 menit video; lambat, bisa dipercepat dengan hanya menganalisis rentang klip) saat klip 2 orang pertama dirender, cache `diarization.json`; id suara -> kiri/kanan lewat rata-rata `mouth` kiri (orang kiri selalu terbaca MediaPipe). Jatuh kembali ke gerak mulut bila gagal. Matikan lewat `reframe.use_voice=false`.
- Catatan jujur: hanya 2 dari 7 klip yang punya pergantian pembicara; ambang 0,5 tidak disetel; belum diuji di video lain. Label satu video lain dengan banyak tanya-jawab untuk validasi.

## Menunggu dari pengguna
0. (SELESAI, lihat atas) **Label pembicara**: jalankan `label-pembicara.bat` untuk 3-4 klip 2 orang, tempel teks hasilnya ke chat, plus `reframe.json` klip yang sama. Lalu jalankan `clipper check-speaker --labels f.txt --reframe *.reframe.json` (cara kerja: `speakercheck.py`), setel ambang di `reframe.merge_signals` pada sebagian klip dan validasi pada klip lain.
   **Hambatan terakhir:** `label-pembicara.bat` memakai *proyek terakhir*, yaitu `20261202-163054-ytdowncom-youtube-media-mwfqkmchvca-kenapa-gta-6-s`, yang **tidak punya klip kandidat** (folder `clips` kosong; `render-ulang.bat` sebelumnya gagal membuka folder yang tidak ada, sudah diperbaiki sehingga kini menampilkan petunjuk). Klip 2 orang ada di proyek **lama** di `data\projects\`. Pilihan: (a) tambahkan opsi memilih proyek ke `label-pembicara.bat`/`render-ulang.bat` (usulan: argumen `--project` sudah ada di `render`; belum di `label-speaker`), atau (b) pengguna memproses ulang video 2 orang (biaya API). Minta nama folder proyek lama itu. Jangan suruh `bersihkan.bat` dulu.
1. Hasil `pilih-ulang.bat` pada video Bu Wiji dengan gaya baru: apakah teaser/judul terasa seperti acuan, bagian mana yang masih beda.
2. Isi ucapan 8 detik pertama `dr_tirta.mp4` (atau transkrip lewat mode Manual `0:00-1:57` + `kirim-data.bat`) untuk menyetel prompt teaser.
3. `candidates.json`/`kirim-ke-claude.zip` dan menit kesalahan sorotan 2 orang.
4. Warna brand AHE untuk garis tepi judul.

## Langkah berikutnya yang disarankan
1. Dengarkan hasil pengguna di atas, setel prompt `hooks.py` dan `GEN_PROMPT` bila teaser kurang kuat.
2. Ukur dan setel deteksi pembicara dengan label manual (lihat "Menunggu dari pengguna" butir 0); cadangan berikutnya: korelasi dengan energi audio atau diarisasi suara di laptop pengguna.
2b. Bereskan alur kerja pengguna (sesi lokal di PC / `update-app.bat`) sebelum memulai tahap 2 agar tidak ada lagi download ZIP manual.
3. Mulai **tahap 2**: backend FastAPI (job queue satu per satu, endpoint upload/link, status progres, daftar kandidat, render, putar klip) + frontend React yang sudah di-build disimpan di repo (laptop tidak butuh Node.js). Panggil skill UI/UX dulu. `Project` di `pipeline.py` sudah memisahkan langkah sehingga bisa dipanggil dari API tanpa mengubah logika.
4. Tahap 5: tombol "Update app" (unduh ZIP/`git pull` dari repo public) dan "Update yt-dlp" (`clipper update-ytdlp` sudah ada).

## Jebakan yang sudah pernah terjadi
- Lockfile `uv` harus punya wheel Windows untuk semua paket CUDA (`required-environments` di `pyproject.toml`).
- Jangan beri `faster-whisper` path file (PyAV 19 error); pakai array dari `load_wav_16k`.
- `settings.json` lama menyimpan semua nilai bawaan lama; sekarang hanya perubahan pengguna yang disimpan, dengan `version`.
- Path ber-kutip dari "Copy as path" menutup jendela `.bat`; semua `.bat` sekarang membuang kutip.
- Run pertama `proses-video.bat` pernah macet di transkripsi 26,5% (GPU 0%); **penyebabnya tidak pernah ditemukan** (tes `tes-gpu.bat` dan `tes-transkripsi.bat` terpisah lancar, run berikutnya juga lancar). Dugaan yang belum terbukti: pengguna mengklik di jendela konsol; pengguna diminta tidak mengklik di dalam jendela. Heartbeat "masih memproses" sekarang dicetak jika ada stall.
- Jika `render` menghasilkan nol klip karena video pendek (Shorts < 40 dtk), sarankan mode Manual.

- `_latest_project()` memilih proyek dengan nama folder terbesar (id berbasis waktu); proyek baru yang kosong (mis. unduhan YouTube yang belum selesai) menyembunyikan proyek lama. `cmd_render` kini berhenti dengan petunjuk jika tidak ada klip, dan tidak membuka folder `clips` yang belum ada.
- Skill `find-skills` (`npx skills find`) tidak menemukan apa pun di sandbox (bahkan kata kunci umum); jaringan kemungkinan memblokir katalog. Tidak ada skill diarisasi/pembicara yang terpasang.

## Kebersihan sandbox
Folder `data/`, `tools/`, video, dan `.venv` tidak di-commit. Sandbox cloud bersifat sementara: pasang ulang dengan `cd backend && uv sync --extra dev` dan `apt-get install -y libegl1 libgles2`.
