# Audit UI dan rencana desain ulang: Clipper Hebat v0.7.0

Disusun 2026-12-06 dari kode `main` (`c990a61`) dan penelusuran app sungguhan (salinan data pemilik, 3 proyek, layar 1366x768, terang dan gelap). Status: **usulan, menunggu keputusan pemilik**. Belum ada kode yang diubah.

---

## 1. Ringkasan

App sudah **lengkap secara fitur** dan alur dasarnya benar (video masuk -> transkrip -> pilih klip -> review -> hasil). Masalahnya ada di **cara fitur itu disajikan**. Setiap fitur baru (versi render, kamera, musik, galeri, preset) ditambahkan sebagai kartu atau baris baru di halaman yang sudah ada. Hasilnya:

1. **Terlalu banyak teks penjelasan, terlalu sedikit tampilan.** Hampir setiap kontrol punya kalimat panjang di bawahnya. Pengguna membaca, bukan melihat.
2. **Halaman panjang dan bertumpuk.** Editor klip = 6 kartu disusun ke bawah plus 2 pemutar video. Pengaturan = 12 tab yang meluber ke samping, ditambah kartu "umum" yang muncul di bawah setiap tab.
3. **Status dan umpan balik lemah.** Pesan galat muncul sebagai toast yang hilang dalam 3 detik. Ada 9 jendela `confirm()` bawaan browser. Antrian menempel di pojok kiri bawah, menutupi sidebar.
4. **Tidak ada sistem desain.** Ada 216 gaya *inline* (`style={{...}}`), ukuran huruf dan jarak ditentukan satu-satu, ikon dicampur tanda panah teks (`←`, `→`, `✓`, `×`).
5. **Hampir tanpa animasi.** Hanya transisi hover 0,15 dtk dan bilah progres. Modal, halaman, dan daftar muncul begitu saja.

**Usulan:** v0.7.0 menjadi **desain ulang UI menyeluruh** di atas fondasi yang sama (React + server yang sama, tanpa mengubah mesin render). Kerangkanya: sistem desain baru -> kerangka app baru -> layar per layar -> poles (animasi, aksesibilitas, teks). Rinciannya di bagian 4-8.

---

## 2. Temuan audit

Tingkat: **T** = tinggi (membingungkan atau membuat salah langkah), **S** = sedang (memperlambat atau terlihat tidak profesional), **R** = rendah (kosmetik).

### 2.1 Struktur dan navigasi

| # | Temuan | Tingkat |
|---|---|---|
| N1 | Halaman proyek: sebelum konten, ada tombol kembali, judul, baris info, **pilihan "Gaya video" selebar layar**, tombol "Atur preset" yang terpisah sendirian, lalu bilah langkah. Sekitar 230 px habis sebelum pekerjaan dimulai (sepertiga layar 768 px). | T |
| N2 | Editor klip tampil **di dalam** halaman langkah: bilah langkah tetap terlihat dengan "Review klip" menyala, ada dua tombol kembali ("Semua proyek" dan "Kembali ke review"). Tidak jelas pengguna sedang di mana. | T |
| N3 | Bilah langkah berfungsi sebagai tab bebas, bukan alur. "Review klip" dicentang selesai begitu 1 klip dirender; "Hasil" tidak pernah bisa selesai. Tidak ada tombol "langkah berikutnya" yang konsisten di setiap langkah. | S |
| N4 | Pengaturan punya **12 tab** dalam satu baris yang meluber (muncul bilah gulir horizontal di 1366 px). Di bawah setiap tab ada kartu kedua (bahasa, notifikasi, tautan ke tab lain) yang tidak berhubungan dengan tab yang dibuka. | T |
| N5 | Pengaturan **tampilan video** (judul, subtitle, musik, preset, logo) bercampur dengan pengaturan **sistem** (kunci API, update, laptop). Padahal yang pertama dipakai tiap minggu dan yang kedua hampir tidak pernah disentuh. | S |
| N6 | Pengaturan ganda: warna garis judul ada di tab Judul **dan** Profil brand; kamus koreksi ada di Profil brand, tetapi tab Transkripsi hanya berisi tautan ke sana. | S |
| N7 | Sisa lama: tab AI masih menampilkan baris "Pemakaian & biaya AI" dengan label **"nanti"**, padahal tab Pemakaian AI sudah ada sejak v0.2. | R |
| N8 | Kaki sidebar berisi teks teknis ("Berjalan di laptop ini saja. Tutup jendela server untuk berhenti.") yang tidak berguna sehari-hari. Ruang bawah sidebar disisihkan 250 px untuk antrian yang menimpa sidebar. | R |

### 2.2 Alur kerja per layar

**Beranda / video baru**

| # | Temuan | Tingkat |
|---|---|---|
| A1 | Video harus dipilih lewat dialog atau dengan **menempel jalur file**. Tidak bisa menyeret file dari Explorer (pywebview 6 bisa memberi jalur lengkap file yang di-drop; perlu dicek). | S |
| A2 | Dua kotak isian terpisah (jalur file dan link YouTube) dengan tombol berbeda ("Proses" dan "Ambil"). Satu kotak yang mengenali sendiri isinya (jalur atau link) lebih sederhana. | S |
| A3 | Setelah video dikirim, pengguna tetap di Beranda. Proyek baru belum muncul dengan status "sedang ditranskripsi"; pengguna harus menunggu tombol "Buka proyek" di panel antrian. | S |
| A4 | Teks petunjuk menyebut "terukur di laptop pemilik": tidak relevan untuk tim. | R |

**Review klip**

| # | Temuan | Tingkat |
|---|---|---|
| R1 | Kartu klip memakai video 9:16 setinggi ±430 px. Di 1366x768 hanya **4 kartu** terlihat dan informasinya (skor, judul, teaser) baru terlihat setelah menggulir. Membandingkan 10 klip = banyak menggulir. | T |
| R2 | Catatan teaser memakai bahasa internal: *"Teaser dipaksa, juri hanya 6/10: teaser-nya kacau ('pelak', 'dia', ...)"*. Berwarna kuning peringatan di hampir semua kartu, jadi peringatannya tidak lagi berarti. | T |
| R3 | Memilih klip ("Pilih") lalu "Render N klip" di bilah bawah: tidak ada "pilih semua" atau "batalkan pilihan", dan tombol "Pilih skor ≥ 75" tidak jelas maksudnya. Aksi lain per klip tersembunyi di menu `...`. | S |
| R4 | Thumbnail video hitam (frame yang diambil jatuh di kilatan atau layar gelap); di mode gelap hampir semua kartu tampak hitam. | S |
| R5 | Pratinjau dibuka di modal kecil; versi render, peringatan, dan tombol Ubah ditumpuk di bawah video. | R |

**Editor klip**

| # | Temuan | Tingkat |
|---|---|---|
| E1 | **Dua pemutar video**: hasil render (kiri, 9:16) dan video sumber (kanan, 16:9, sangat besar). Timeline baru terlihat setelah menggulir. Pengguna tidak bisa melihat video dan timeline bersamaan. | T |
| E2 | Enam kartu ditumpuk ke bawah (teks, rentang, transkrip, teaser, kamera, musik, caption). Tidak ada pengelompokan; caption ada di paling bawah. | T |
| E3 | Bilah "Simpan" melayang dan menutupi bagian bawah konten. | S |
| E4 | Tidak ada pintasan papan ketik (spasi = putar, panah = geser, `I`/`O` = awal/akhir) dan tidak ada **urungkan (Ctrl+Z)**. Ini standar di semua editor video. | S |
| E5 | Timeline hanya menampilkan rentang klip. Potongan teaser, judul, dan bagian kamera tidak terlihat di timeline yang sama. | S |

**Hasil**

| # | Temuan | Tingkat |
|---|---|---|
| H1 | Judul postingan tampil dua kali (sebagai judul kartu dan kotak salin). | R |
| H2 | Tidak ada "Unduh semua" atau penanda klip yang sudah diunggah ke TikTok/Reels. | S |
| H3 | Thumbnail hitam (sama dengan R4). | S |

**Transkrip, Pilih klip**: secara umum sudah baik. Catatan: kotak "Mulai dari menit / Sampai menit" berupa teks bebas tanpa format; contoh petunjuk AI sebagai tombol cukup bagus.

### 2.3 Umpan balik, status, dan kesalahan

| # | Temuan | Tingkat |
|---|---|---|
| F1 | **Galat ditampilkan sebagai toast** di tengah atas yang hilang sendiri. Sukses dan galat tampak sama (satu warna). Pesan galat panjang terpotong atau hilang sebelum terbaca. | T |
| F2 | 9 jendela `confirm()` bawaan browser (hapus kunci API, buang klip, hapus versi, tinggalkan editor, dll.). Tampilannya tidak sesuai app dan judulnya tidak bisa diatur. | S |
| F3 | Panel antrian: lebar 208 px, menempel di kiri bawah di atas sidebar, bisa diciutkan. Progres sebuah proyek tidak tampil di baris proyek itu sendiri. | S |
| F4 | Status memuat berupa teks "Memuat...". Gambar galeri yang sedang dibuat tampil sebagai ikon gambar rusak. | S |
| F5 | Pengaturan tersimpan otomatis dan memunculkan toast "Disimpan" di **setiap** perubahan, termasuk setiap klik saklar. Kotak angka tersimpan saat kursor keluar dari kotak; tidak terlihat kapan nilai sudah tersimpan. | R |

### 2.4 Tampilan dan konsistensi

| # | Temuan | Tingkat |
|---|---|---|
| V1 | Tidak ada skala jarak dan tipografi: 216 gaya inline, ukuran huruf 11-24 px dipilih satu-satu. | S |
| V2 | Label kecil berbentuk pil dipakai untuk banyak arti (status render, skor, versi, "2 orang", status proyek). Warna kuning berarti "perlu dicek" di Beranda dan "teaser lemah" di Review. | S |
| V3 | Ikon buatan sendiri (sedikit), dicampur tanda panah dan centang dari teks. | R |
| V4 | Mode gelap hanya mengikuti Windows; tidak ada pilihan Terang / Gelap / Ikuti Windows. | R |
| V5 | Logo app = ikon "play" generik, belum terasa sebagai brand Clipper Hebat. | R |
| V6 | Input angka dipakai untuk nilai yang lebih cocok sebagai penggeser (zoom teaser 1,12; volume SFX 1; ukuran judul 165; kepekatan logo). | S |

### 2.5 Animasi dan interaksi mikro

| # | Temuan | Tingkat |
|---|---|---|
| M1 | Tidak ada transisi halaman, modal, menu, atau toast. Semuanya muncul dan hilang seketika. | S |
| M2 | Tidak ada umpan balik saat klip dipilih, saat render selesai (klip "muncul"), atau saat menyeret garis timeline (selain garis itu sendiri). | R |
| M3 | Tidak ada penanganan `prefers-reduced-motion`. | R |

### 2.6 Bahasa dan teks

| # | Temuan | Tingkat |
|---|---|---|
| B1 | Teks petunjuk panjang di bawah hampir setiap kontrol (contoh: kartu Musik latar di editor = 4 kalimat). | T |
| B2 | Istilah teknis tampil ke pengguna: LUFS, bitrate, encoder, NVENC, Remotion, Node.js, "juri", "teaser dipaksa", "kandidat". | S |
| B3 | Catatan dari server (catatan teaser, peringatan render) tetap berbahasa Indonesia saat UI berbahasa Inggris. | S |

### 2.7 Aksesibilitas dan kebiasaan pakai

| # | Temuan | Tingkat |
|---|---|---|
| X1 | Modal tidak mengunci fokus; menu `...` tidak bisa dipakai dengan panah papan ketik; timeline (kanvas) tidak bisa dipakai dengan papan ketik. | S |
| X2 | Status penting dibedakan hanya lewat warna (pil). | R |
| X3 | Layar sempit sudah ditangani (navigasi bawah), tetapi app desktop jarang dipakai selebar < 760 px. Prioritas rendah. | R |

### 2.8 Kode frontend

| # | Temuan | Tingkat |
|---|---|---|
| K1 | `Settings.tsx` 619 baris, `ClipEditor.tsx` 552 baris; komponen dasar (tombol, dialog, menu) tidak dipisahkan. | S |
| K2 | Tidak ada tes frontend (CI hanya `npm run build`). Desain ulang sebesar ini butuh tes komponen dan tes alur. | S |

---

## 3. Prinsip desain (pegangan untuk setiap layar)

1. **Satu tujuan utama per layar, satu tombol utama.** Tombol ungu hanya satu di setiap layar dan selalu berarti "langkah berikutnya".
2. **Tunjukkan, jangan jelaskan.** Gaya dipilih dari gambar dan video contoh, bukan dari deskripsi. Penjelasan dipindah ke ikon `?` (tooltip) atau tautan "Pelajari".
3. **Dasar dulu, lanjutan disembunyikan.** Setiap kelompok pengaturan punya bagian "Lanjutan" yang tertutup. Pengguna baru hanya melihat yang penting.
4. **Status selalu terlihat.** Pekerjaan yang berjalan tampil di tempat ia berpengaruh (baris proyek, kartu klip), bukan hanya di panel antrian.
5. **Bisa diurungkan, bukan ditanya.** Aksi yang bisa dibatalkan (buang klip, matikan teaser) langsung dijalankan dengan toast "Urungkan". Konfirmasi hanya untuk yang permanen (hapus file).
6. **Konsisten.** Satu jenis komponen untuk satu jenis tugas, jarak dan ukuran dari token yang sama, ikon dari satu set.
7. **Cepat terasa cepat.** Kerangka abu-abu (skeleton) saat memuat, animasi pendek (120-250 ms), tidak ada animasi yang memperlambat pekerjaan.

---

## 4. Usulan per layar

### 4.1 Kerangka app (shell)

```
+------------+------------------------------------------------------+
| [logo] CH  |  Proyek / Bikin Podcast...            [Gaya ▾] [⋯]   |  <- bilah atas: jejak lokasi + aksi halaman
|            |------------------------------------------------------|
| Beranda    |                                                      |
| Proyek     |                 konten halaman                       |
| Gaya video |                                                      |
| Pengaturan |                                                      |
|            |                                                      |
|  ...       |                                                      |
| Aktivitas ●2  <- ikon antrian dengan jumlah; klik = laci kanan    |
| v0.7.0  ⬆  |                                                      |
+------------+------------------------------------------------------+
```

- Sidebar: **Beranda, Proyek, Gaya video (baru), Pengaturan**. Di bawah: **Aktivitas** (pengganti panel antrian) dengan angka, versi app + tanda update, "Bantuan & laporan".
- **Laci Aktivitas** dari kanan: pekerjaan berjalan (persen, berjalan, sisa, jam selesai), menunggu, gagal (pesan lengkap + Coba lagi + Laporkan), riwayat hari ini. Ditutup tanpa menutupi apa pun.
- **Bilah atas per halaman**: jejak lokasi (*Proyek / Nama proyek / clip03*), aksi halaman di kanan. Tombol kembali terpisah dihapus.
- Ringkasan progres pekerjaan aktif juga tampil kecil di sidebar (bilah tipis di bawah "Aktivitas"), jadi selalu terlihat.

### 4.2 Beranda

- Satu **area besar "Tarik video ke sini"** (atau klik untuk memilih). Di bawahnya satu kotak: "Tempel jalur file atau link YouTube" yang mengenali sendiri isinya.
- Setelah dikirim, langsung **pindah ke halaman proyek baru** yang menampilkan progres transkripsi (persen, sisa, jam selesai) dan apa yang bisa dilakukan sambil menunggu.
- Daftar "Lanjutkan pekerjaan": proyek terakhir sebagai kartu dengan gambar sampul, status dalam kata biasa ("3 klip siap", "Menunggu review", "Transkripsi 45%") dan tombol langsung ke langkah berikutnya.

### 4.3 Daftar proyek

- Tampilan kisi (sampul) dan daftar (tabel), cari nama, urutkan (terbaru, nama), saring status.
- Aksi per proyek lewat menu `⋯`: Buka folder, Ganti gaya video, Hapus.

### 4.4 Ruang kerja proyek

- Kepala ringkas satu baris: nama, durasi, jumlah klip; **Gaya video** jadi tombol kecil di bilah atas (membuka popover pilihan preset dengan contoh gambar).
- **Bilah langkah sebagai alur**: `1 Transkrip ✓ — 2 Pilih klip ✓ — 3 Review (10) — 4 Hasil (3)`. Angka = jumlah isi. Setiap langkah diakhiri tombol utama ke langkah berikutnya.

### 4.5 Review klip (perubahan terbesar kedua)

```
+-------------------------------+----------------------------------+
| [Semua 10] [Dipilih 3] [Cek 2] |                                  |
| [☐ pilih semua]  urut: skor ▾  |        pratinjau 9:16            |
|                               |        (render atau sumber)       |
| [▣] clip01  90  0:55  ✓       |                                  |
| [▣] clip02  88  1:00  !       |  BADAN ATLETIS, KOK BISA ...     |
| [ ] clip03  86  1:27          |  Teaser: "Kalau dia punya..."    |
| ...  (kartu kecil / baris)    |  Penilaian AI: teaser lemah (6/10)|
|                               |  [Ubah] [Render ulang] [⋯]       |
+-------------------------------+----------------------------------+
| 3 dipilih   [Buang] [Tanpa teaser]              [Render 3 klip →] |
+------------------------------------------------------------------+
```

- **Daftar + panel detail**: kiri = kartu kecil (sampul 9:16 kecil atau baris), kanan = pratinjau besar klip yang sedang disorot beserta judul, teaser, penilaian, dan aksi. Membandingkan klip tanpa menggulir.
- Kotak centang, pilih semua, **aksi massal** di bilah bawah (Render, Buang, Tanpa teaser).
- Penilaian AI dalam kata biasa dengan satu ikon: *"Teaser kuat"*, *"Teaser lemah: perlu dicek"*, *"Tanpa teaser"*. Rincian juri tersedia saat diklik.
- Papan ketik: ↑/↓ pindah klip, spasi putar, `X` pilih, `E` ubah.
- Sampul gambar dibuat server (JPG dari frame judul), bukan `<video>` yang sering hitam.

### 4.6 Editor klip (perubahan terbesar)

Editor menjadi **ruang kerja layar penuh** (bilah langkah proyek disembunyikan), dengan tata letak seperti editor video umum:

```
+--------------------------------------------------------------------+
| ← clip01  BADAN ATLETIS...        [Urungkan][Ulangi]  [Simpan][Render]|
+----------------+-----------------------------+---------------------+
|                | Teks di sekitar klip         | [Teks][Teaser]      |
|   pratinjau    | (transkrip, blok untuk       | [Kamera][Musik]     |
|     9:16       |  rentang / teaser)           | [Caption]           |
|  (satu pemutar)|                             |  panel pengaturan   |
|                |                             |  bagian terpilih    |
+----------------+-----------------------------+---------------------+
| timeline: [teaser1][teaser2] | judul | ========= klip ========= |    |
|           gelombang suara + garis awal/akhir + bagian kamera        |
+--------------------------------------------------------------------+
```

- **Satu pemutar.** Pratinjau memutar urutan sesungguhnya (teaser -> judul -> klip) dari video sumber, dipotong ke 9:16 bila memungkinkan; hasil render bisa dipilih di sebelahnya ("Lihat hasil render vN").
- **Timeline penuh di bawah**, selalu terlihat: jalur teaser, judul, klip, dan bagian kamera di satu sumbu waktu, bisa diperbesar/diperkecil.
- Panel kanan dengan tab **Teks, Teaser, Kamera, Musik, Caption** menggantikan 6 kartu bertumpuk.
- **Urungkan/Ulangi** (Ctrl+Z / Ctrl+Y), pintasan spasi, `I`/`O`, ←/→ (0,1 dtk), Shift+←/→ (1 dtk).
- Bilah simpan pindah ke bilah atas editor (tidak menutupi konten); perubahan yang belum disimpan ditandai titik di tombol Simpan.

### 4.7 Hasil

- Kisi klip jadi dengan sampul; satu klik = putar di modal besar.
- Per klip: **Salin caption** (sudah termasuk hashtag dan kredit musik), Unduh, Ubah, dan tanda **"Sudah diunggah"** (centang manual, tersimpan) supaya tim tahu mana yang sudah dipakai.
- Bilah atas: **Unduh semua (zip)**, Salin semua caption, Buka folder.

### 4.8 Gaya video (menu baru, pengganti 5 tab pengaturan)

Menggabungkan tab Judul & teaser, Subtitle, Musik, Preset gaya, dan bagian logo dari Profil brand.

```
+-----------------------------------------+----------------------+
| Preset: [Klasik ▾]  [Simpan sebagai...] |                      |
|-----------------------------------------|   CONTOH BERGERAK    |
| ▸ Judul       (galeri gaya + animasi)   |   9:16, diputar      |
| ▸ Subtitle    (galeri gaya + huruf)     |   ulang otomatis     |
| ▸ Teaser & transisi                     |   setiap ada         |
| ▸ Efek suara                            |   perubahan          |
| ▸ Musik latar                           |                      |
| ▸ Logo                                  |                      |
+-----------------------------------------+----------------------+
```

- **Pratinjau tetap di kanan** (lengket saat menggulir) yang selalu memperlihatkan hasil pengaturan sekarang: gambar instan saat berubah, video contoh dengan satu klik.
- Preset di paling atas: memilih preset = semua bagian berubah; mengubah satu bagian = muncul "Preset diubah: Simpan / Kembalikan".
- Setiap bagian: pilihan visual dulu (galeri), lalu "Lanjutan" tertutup (ukuran, warna, durasi).
- Penggeser untuk zoom teaser, volume efek suara, volume musik, ukuran judul, kepekatan logo.

### 4.9 Pengaturan (yang tersisa: sistem)

Navigasi kiri bertingkat, bukan 12 tab:

- **Umum**: bahasa, tema (Terang / Gelap / Ikuti Windows), notifikasi dan bunyi.
- **AI**: penyedia, model, kunci API, bahasa caption, pilih klip (jumlah, durasi, tata letak 2 orang).
- **Brand**: nama, keterangan, hashtag, kamus koreksi.
- **Transkripsi**: mesin, perangkat, model.
- **Export**: rasio, resolusi, fps, kualitas, format, pemroses, kerasnya suara, jumlah versi.
- **Laptop ini**: benchmark, lokasi data.
- **Pemakaian AI**.
- **Update & tentang**: update app, yt-dlp, Remotion, laporkan masalah, versi.

### 4.10 Umpan balik dan status (berlaku di semua layar)

- **Toast bertumpuk di kanan bawah** dengan jenis (sukses / info / galat), ikon, dan tombol aksi ("Urungkan", "Buka", "Lihat detail"). Galat **tidak hilang sendiri**.
- Galat isian tampil **di bawah kotaknya**, bukan sebagai toast.
- **Dialog konfirmasi buatan app** (judul, penjelasan singkat, tombol merah untuk aksi berbahaya) menggantikan semua `confirm()`.
- Penyimpanan otomatis pengaturan: indikator kecil "Tersimpan ✓" di samping kontrol, tanpa toast.
- Kerangka abu-abu (skeleton) untuk daftar, kartu, dan galeri yang sedang dimuat; gambar galeri yang sedang dibuat memakai animasi kilau, bukan ikon rusak.
- Keadaan kosong: ilustrasi kecil + satu kalimat + satu tombol.

---

## 5. Sistem desain

**Token (variabel CSS):**

- Jarak: skala 4 px (4, 8, 12, 16, 24, 32, 48).
- Huruf: Poppins; skala 12 / 13 / 14 / 16 / 20 / 24 / 32; tebal 400 / 500 / 600 / 700.
- Sudut: 6 (kecil), 10 (kontrol), 14 (kartu), 20 (panel).
- Bayangan: 3 tingkat (kartu, menu/popover, dialog).
- Warna semantik: utama (Ungu Ahe `#851a87`), aksen (Oranye `#ef851a`), sukses, peringatan, bahaya, info, netral 50-900; masing-masing untuk terang dan gelap, kontras teks minimal 4,5:1 (WCAG AA).
- Gerak: durasi 120 / 200 / 300 ms, kurva *ease-out* untuk masuk dan *ease-in* untuk keluar.

**Komponen dasar (satu file per komponen, dipakai di semua layar):**
Button (utama, biasa, hantu, bahaya; ukuran kecil/sedang), IconButton, Input, Textarea, Select (dengan cari bila panjang), Switch, Slider, SegmentedControl, Tabs, Card, Badge (status dengan ikon), Tooltip, Popover, Menu (papan ketik), Dialog (kunci fokus), ConfirmDialog, Drawer, Toast, Skeleton, ProgressBar, EmptyState, VideoThumb (sampul + durasi + status), Kbd (tanda pintasan).

**Pustaka yang diusulkan (semua lisensi bebas, dibundel ke build, tim tetap tidak perlu Node):**

| Pustaka | Untuk | Lisensi | Alasan |
|---|---|---|---|
| Radix UI Primitives | Dialog, Menu, Popover, Tooltip, Select, Slider, Tabs | MIT | Perilaku papan ketik dan fokus sudah benar; tampilannya tetap milik kita |
| Lucide | ikon | ISC | Satu set ikon konsisten (±1.500 ikon), hanya yang dipakai ikut dibundel |
| (tanpa pustaka) View Transitions API + CSS | animasi halaman dan elemen | bawaan WebView2 | Tidak menambah ukuran; sudah didukung mesin Chromium di WebView2 |
| Vitest + Testing Library | tes komponen dan alur | MIT | CI saat ini tidak menguji frontend sama sekali |

Alternatif tanpa Radix: membuat sendiri dialog, menu, dan popover yang aksesibel. Bisa, tetapi lebih lama dan lebih rawan.

---

## 6. Animasi

Aturan: animasi menjelaskan **dari mana sesuatu datang dan ke mana perginya**, tidak pernah menahan pengguna. Semua mati otomatis bila Windows mengatur "kurangi animasi".

| Tempat | Animasi | Durasi |
|---|---|---|
| Pindah halaman / langkah | geser-pudar halus (View Transitions) | 200 ms |
| Dialog | latar memudar, kotak membesar dari 96% | 200 ms |
| Laci Aktivitas, panel editor | geser dari tepi | 250 ms |
| Menu, popover, tooltip | pudar + geser 4 px | 120 ms |
| Toast | masuk dari kanan, keluar memudar | 200 ms |
| Kartu klip | sorot naik 2 px + bayangan saat hover; centang "memantul" saat dipilih | 120 ms |
| Render selesai | sampul klip memudar masuk + lencana "baru" sebentar | 300 ms |
| Progres | bilah bergerak halus; kilau berjalan selama pekerjaan aktif | terus-menerus |
| Memuat | skeleton berdenyut | 1,2 dtk / siklus |
| Timeline | garis awal/akhir "menempel" ke batas kata dengan sedikit pegas | 120 ms |
| Tersimpan | tanda "✓ Tersimpan" muncul lalu memudar | 1,5 dtk |

---

## 7. Teks

- Petunjuk panjang pindah ke tooltip `?`; teks yang tetap tampil maksimal satu baris.
- Daftar istilah pengganti (Indonesia / Inggris), contoh:
  - "kandidat" -> "klip usulan" / "suggested clip"
  - "juri AI", "teaser dipaksa" -> "penilaian AI", "teaser lemah" / "AI rating", "weak teaser"
  - "LUFS" -> "Kerasnya suara" (angka di Lanjutan)
  - "Encoder / NVENC" -> "Pemroses render: kartu grafis / prosesor"
  - "Remotion" -> "Subtitle animasi" (nama teknis di Lanjutan)
- Catatan dari server (catatan teaser, peringatan render) diberi kode + teks dua bahasa, seperti judul pekerjaan antrian sekarang, supaya UI Inggris tidak memuat kalimat Indonesia.

---

## 8. Rencana kerja v0.7.0

Satu issue induk "Desain ulang UI v0.7.0" dengan sub-issue per bagian; setiap bagian = cabang + PR + tes, seperti biasa. Urutan dipilih supaya app tetap bisa dipakai di setiap langkah (tidak ada masa "setengah jadi" di `main`).

| Bagian | Isi | Perkiraan |
|---|---|---|
| **0. Mockup** | Mockup klik baru (`frontend/mockup` v3, data asli) untuk Review, Editor, Gaya video, Pengaturan. **Disetujui pemilik sebelum kode.** | 1 sesi |
| **1. Fondasi** | Token, komponen dasar, ikon Lucide, Toast/Dialog/ConfirmDialog, pilihan tema, Vitest di CI. Semua `confirm()` dan toast galat diganti. | 1 sesi |
| **2. Kerangka** | Sidebar baru, bilah atas + jejak lokasi, laci Aktivitas, progres di sidebar, transisi halaman. | 1 sesi |
| **3. Beranda + Proyek** | Tarik-lepas video, satu kotak jalur/link, langsung ke proyek baru, sampul JPG dari server, kisi/daftar + cari. | 1 sesi |
| **4. Ruang kerja + Review** | Kepala ringkas, alur langkah, daftar + panel detail, aksi massal, penilaian dalam kata biasa, pintasan. | 1-2 sesi |
| **5. Editor** | Layar penuh, satu pemutar, timeline berjalur, panel bertab, urungkan/ulangi, pintasan. | 2 sesi |
| **6. Hasil** | Unduh semua (zip), tanda "sudah diunggah", modal putar besar. | 0,5 sesi |
| **7. Gaya video + Pengaturan** | Menu Gaya video dengan pratinjau tetap, penggeser, Pengaturan bertingkat, hapus duplikat dan sisa "nanti". | 1-2 sesi |
| **8. Poles** | Animasi lengkap, kurangi animasi, aksesibilitas (fokus, papan ketik), istilah, catatan server dua bahasa, tinjauan kontras. | 1 sesi |
| **Rilis** | Beta per beberapa bagian, daftar uji rilis diperbarui (layar baru), stabil setelah lulus. | - |

Total perkiraan: **±9-11 sesi**. Mesin (transkripsi, AI, render) tidak diubah, kecuali tambahan kecil di server: sampul JPG, unduh zip, tanda "sudah diunggah", dan catatan dua bahasa.

**Yang sengaja tidak termasuk:** fitur baru di luar UI (cutaway, emoji, B-roll), perubahan mesin render, dan tampilan ponsel (app hanya dibuka di laptop).

---

## 9. Keputusan pemilik (2026-12-06)

1. **Nomor versi:** `v0.7.0` stabil dirilis dulu seperti sekarang (setelah uji beta.3); desain ulang UI menjadi **`v1.0.0`**.
2. **Mockup dulu:** ya. Bagian 0 disetujui pemilik sebelum kode ditulis.
3. **Menu "Gaya video" terpisah dari Pengaturan:** ya.
4. **Tata letak Review:** daftar + panel detail.
5. **Pustaka:** Radix UI + Lucide + Vitest disetujui.
6. **Tema:** pilihan Terang / Gelap / Ikuti Windows (bawaan ikut Windows).
7. **Hasil:** penanda "Sudah diunggah" disetujui.

Judul dokumen dan nama berkas masih memakai "v0.7" karena rencana ditulis sebelum keputusan nomor versi; isinya berlaku untuk **v1.0.0**.
