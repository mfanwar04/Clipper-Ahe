# Daftar uji rilis

Dijalankan di laptop pemilik (beta) **sebelum** sebuah versi dinaikkan ke saluran stabil untuk tim.
Tes otomatis di GitHub tidak punya GPU, AI sungguhan, maupun akses YouTube; daftar ini menutup celah itu.
Perkiraan waktu: ±10 menit untuk no. 1-9, ±15 menit untuk no. 10-16, ±30 menit untuk no. 17-26 (belum termasuk menunggu render).

| # | Cek | Lulus bila |
|---|-----|-----------|
| 1 | Tes GPU (`tes-gpu.bat`, nanti tombol Tes GPU) | Transkripsi memakai GPU, tidak jatuh ke prosesor |
| 2 | Video nyata baru ±10 menit, transkripsi lokal | Selesai, perkiraan jam selesai meleset < 1 menit |
| 3 | Pilih klip mode Otomatis dengan AI asli | Kandidat muncul, ada judul, caption, hashtag |
| 4 | Daftar permintaan (template tim) | Judul dipakai apa adanya, waktu terbaca benar |
| 5 | Render 2 klip (1 orang dan 2 orang) | Video diputar normal, judul + teaser + subtitle benar, NVENC terpakai |
| 6 | Proyek lama dibuka | Terbuka tanpa diproses ulang, klip lama masih bisa diputar |
| 7 | Link YouTube pendek milik sendiri | Terunduh; bila gagal, pesan menyarankan Update yt-dlp |
| 8 | Pengaturan > Update app: update dari versi sebelumnya, lalu "Kembali ke versi sebelumnya", lalu update lagi | Jendela pembaru muncul dan tertutup sendiri, app terbuka lagi di versi yang benar (kaki sidebar), data proyek, kunci API, pengaturan utuh; cadangan di `data\backups` |
| 9 | Pengaturan > Pemakaian AI setelah cek no. 3 | Panggilan pilih klip, teaser, juri tercatat di proyek yang benar; token wajar; biaya Rp mendekati tagihan di konsol penyedia |

### Tambahan sejak v0.3.0 (Kiriman B: versi render, editor klip, kamera per bagian)

Pakai satu proyek lama yang sudah punya klip hasil render (mis. "Uji rilis v0.2.0 (10 menit)"). Hanya no. 13 memakai AI berbayar (±Rp1.000-2.000).

| # | Cek | Lulus bila |
|---|-----|-----------|
| 10 | Hasil > render ulang satu klip dua kali tanpa mengubah apa pun, lalu "Pakai versi ini" pada versi pertama | Tiap render jadi versi baru (v1, v2, v3) dengan keterangan perubahan ("sama" bila tidak ada yang diubah); setelah "Pakai versi ini" video yang diputar dan file di folder klip = versi pertama; klip lain tidak berubah |
| 11 | Review > **Ubah** pada klip: tarik garis awal dan akhir di timeline, lalu tombol -0,5 / +0,5 dtk | Garis menempel ke awal/akhir kata saat dilepas (tombol +-0,5 sengaja tidak menempel); durasi berwarna kuning bila di luar 30-90 dtk; "Putar rentang" memutar tepat rentang baru |
| 12 | Di editor: blok teks di luar klip -> "Tambah sebagai potongan teaser"; coba juga blok teks di dalam klip; ubah "Teks judul di video"; **Simpan & render ulang** | Teaser dari luar klip diterima, dari dalam klip ditolak dengan pesan jelas; render jadi versi baru yang keterangan perubahannya menyebut rentang, teaser dan judul; video hasil: teaser -> kilat putih -> judul baru -> klip dari awal rentang baru, tidak ada kalimat terdengar dua kali |
| 13 | Di editor: "Minta AI cari teaser lain" (AI asli) | Teaser baru muncul, tidak memakai potongan yang sudah dipakai klip lain; panggilan tercatat di Pemakaian AI pada proyek yang benar |
| 14 | Di editor, kartu **Kamera per bagian** pada klip 2 orang: teaser -> Tampil penuh, klip utama -> Atas-bawah, lalu Simpan & render ulang; kembalikan semua ke Otomatis dan render lagi | Video hasil memakai mode yang dipilih di bagian yang benar; mode render terakhir ditandai "(dipakai sekarang)"; Otomatis menghasilkan gambar seperti sebelum fitur ini ada |
| 15 | Klip 1 orang: pilih "Gantian pembicara" atau "Atas-bawah" | Tidak gagal; jatuh ke mode terdekat dengan catatan |
| 16 | Editor di lebar layar sempit (jendela app dikecilkan) | Tidak ada gulir ke samping; tombol tetap bisa ditekan |

### Tambahan sejak v0.4.0 (hapus proyek, benchmark sekali, cek update, gaya subtitle/judul, animasi, efek suara, preset)

Pakai proyek lama dengan klip 2 orang yang sudah dirender. Tidak ada cek yang memakai AI berbayar. Pasang Remotion mengunduh ±250 MB (±1-3 menit).

| # | Cek | Lulus bila |
|---|-----|-----------|
| 17 | Proyek > hapus proyek uji: sekali "Hapus dari daftar saja", sekali "Hapus sekalian file-nya" (pakai proyek yang memang boleh dibuang) | Pilihan pertama: proyek hilang dari daftar, foldernya ada di `data\projects-arsip`; pilihan kedua: folder masuk Recycle Bin; proyek lain utuh |
| 18 | Tutup dan buka app lagi (setelah update ke versi ini) | Benchmark **tidak** berjalan lagi otomatis; Pengaturan > Laptop ini menampilkan catatan benchmark dengan tombol Salin |
| 19 | Buka app saat ada versi baru di saluran (mis. saat update dari versi sebelumnya ke beta ini) | Pop-up versi baru muncul sekali; dibuka lagi tidak muncul lagi untuk versi yang sama |
| 20 | Pengaturan > Subtitle, mesin bawaan: gaya baru Muncul per kata / Kotak / Satu kata, render 1 klip tiap gaya | Video hasil memakai gaya yang dipilih, subtitle tidak menutupi wajah, judul tetap tampil |
| 21 | Pengaturan > Subtitle > Mesin subtitle Remotion > **Pasang Remotion**, lalu render 1 klip per gaya Remotion (6 gaya) | Pemasangan selesai dengan progres + jam selesai; tiap render memakai gaya Remotion yang dipilih (bukan peringatan "pakai ASS"); waktu render wajar (±1 menit per klip 35 dtk) |
| 22 | Pengaturan > Judul & teaser: tiap **Gaya judul** (5) dan posisi atas/tengah/bawah, lihat contoh gambar; lalu **Contoh bergerak** | Contoh gambar berubah sesuai pilihan; contoh bergerak ±5 dtk menampilkan animasi masuk/keluar dan transisi yang dipilih |
| 23 | Ganti **Animasi masuk**/**keluar** dan **Transisi** (mis. zoom, lingkaran, kabur), render 1 klip | Video hasil memakai animasi + transisi itu; panjang klip sama dengan sebelumnya (transisi tidak memotong/menambah durasi); versi baru berketerangan perubahan tampilan |
| 24 | **Set efek suara**: tekan Dengarkan tiap set (5), render 1 klip dengan set selain Klasik | Tiap set terdengar berbeda, Klasik = suara lama; volume efek di video seimbang dengan suara bicara |
| 25 | Pengaturan > Preset: Pakai preset bawaan (mis. Energik), simpan pengaturan sekarang sebagai preset sendiri, hapus preset sendiri itu | Pengaturan ikut berubah, warna brand tidak berubah; preset sendiri muncul lalu hilang setelah dihapus |
| 26 | Halaman proyek > **Gaya video**: pilih preset lain dari pengaturan umum, render 1 klip; lalu hapus preset itu dan buka proyeknya lagi | Render proyek memakai preset proyek (proyek lain tetap pakai pengaturan umum); setelah preset dihapus muncul peringatan, render tidak gagal |

### Tambahan sejak v0.5.0 (jendela app, pindah data, installer: issue #43)

| No | Langkah | Hasil yang diharapkan |
|---|---|---|
| 27 | Buka app dari `buka-clipper.bat` (folder app git) atau ikon Desktop | Jendela app sendiri tanpa jendela hitam, ikon AHE di taskbar; buka kedua kali = jendela yang sama muncul |
| 28 | Tutup jendela saat ada tugas di Antrian: coba *Lanjut di latar*, buka lagi dari ikon tray, lalu *Hentikan & tutup* | Tugas jalan terus di latar; jendela kembali; tutup menghentikan tugas dan app |
| 29 | Pengaturan > Update app dari jendela app: update ke rilis ini | Jendela pembaru dengan progres, app terbuka lagi sendiri di jendela app dengan versi baru |
| 30 | Pengaturan > Laptop ini > Lokasi data: pindah ke drive D:, lalu kembali | Progres + jam selesai, app terbuka lagi, proyek dan klip tetap ada |
| 31 | Laptop lain/akun Windows lain: unduh `ClipperHebat-Setup.exe` dari Release, pasang ke `D:\ClipperHebat` | "Run anyway" lalu pemasangan tanpa admin; progres langkah library/FFmpeg dengan persen, sisa dan jam selesai; shortcut Desktop + Start Menu; app terbuka di akhir |
| 32 | Laptop tanpa GPU NVIDIA (atau lihat `pemasangan.json`) | `cuda: false`, folder `backend\.venv\Lib\site-packages\nvidia` tidak ada; transkripsi tetap jalan di CPU |
| 33 | Saat pemasangan library, cabut internet | Pesan gagal yang jelas + **Coba lagi**; setelah internet kembali, Coba lagi berhasil |
| 34 | Proses 1 video pendek di app hasil installer, lalu Update app ke rilis berikutnya (beta) | Proses sampai render berhasil; update cara zip berhasil, app terbuka lagi |
| 35 | Uninstall dari Settings Windows: jawab **Tidak**, pasang lagi ke folder yang sama; lalu uninstall jawab **Ya** | Tidak = proyek tetap ada dan muncul lagi setelah pasang ulang; Ya = folder data masuk Recycle Bin, folder app hilang |
| 36 | Installer: tekan **Batal** di langkah library; lalu uninstall dan jawab **No** di "Are you sure" | Halaman akhir tidak menyebut internet; tidak ada pertanyaan hapus data bila uninstall dibatalkan (#108) |
| 37 | Pengaturan > Musik: nyalakan musik latar, **Dengar** tiap lagu, **Tambah musik...** 1 file MP3 sendiri, hapus centang satu lagu | Lagu bawaan + tambahan tampil dengan durasi; lagu tanpa centang tidak dipakai; render 3 klip = lagu bergiliran, musik mengecil saat orang bicara |
| 38 | Editor klip > Musik latar: pilih lagu lain, lalu **Tanpa musik**, render ulang tiap kali; Pengaturan > Musik > Musik mulai = saat judul muncul | Versi render baru dengan perubahan "musik"; tanpa musik = hanya suara klip; teaser tanpa musik bila mulai saat judul |

Catat hasilnya di PR rilis (centang per nomor). Satu saja gagal = jangan naikkan ke stabil.

## Cara membuat rilis (update satu klik membaca rilis GitHub)

1. **Beta:** di GitHub, Releases > *Draft a new release* > tag baru dari `main`, mis. `v0.2.0-beta.1`, centang
   **Set as a pre-release**, tulis "Apa yang baru" (tampil di app), *Publish*. Hanya laptop bersaluran Beta yang melihatnya.
2. Pakai beberapa hari di laptop pemilik, jalankan daftar uji di atas.
3. **Stabil:** buat rilis baru tanpa centang pre-release, tag tanpa `-beta`, mis. `v0.2.0`, pada commit yang sama.
   Laptop tim (saluran Stabil) lalu melihat tombol "Update sekarang".
4. Setelah rilis diterbitkan, GitHub Actions (workflow *Installer*) membuat `ClipperHebat-Setup.exe` dan melampirkannya
   ke rilis itu (±10 menit). Laptop baru memasang dari file itu.
5. Nama tag wajib `vX.Y.Z` atau `vX.Y.Z-beta.N`; tag lain diabaikan app. Jangan memindahkan atau menghapus tag yang sudah dirilis
   (laptop yang ingin kembali ke versi itu membutuhkannya).
