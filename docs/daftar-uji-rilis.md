# Daftar uji rilis

Dijalankan di laptop pemilik (beta) **sebelum** sebuah versi dinaikkan ke saluran stabil untuk tim.
Tes otomatis di GitHub tidak punya GPU, AI sungguhan, maupun akses YouTube; daftar ini menutup celah itu.
Perkiraan waktu: ±10 menit untuk no. 1-9, ±15 menit untuk no. 10-16 (belum termasuk menunggu render).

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

Catat hasilnya di PR rilis (centang per nomor). Satu saja gagal = jangan naikkan ke stabil.

## Cara membuat rilis (update satu klik membaca rilis GitHub)

1. **Beta:** di GitHub, Releases > *Draft a new release* > tag baru dari `main`, mis. `v0.2.0-beta.1`, centang
   **Set as a pre-release**, tulis "Apa yang baru" (tampil di app), *Publish*. Hanya laptop bersaluran Beta yang melihatnya.
2. Pakai beberapa hari di laptop pemilik, jalankan daftar uji di atas.
3. **Stabil:** buat rilis baru tanpa centang pre-release, tag tanpa `-beta`, mis. `v0.2.0`, pada commit yang sama.
   Laptop tim (saluran Stabil) lalu melihat tombol "Update sekarang".
4. Nama tag wajib `vX.Y.Z` atau `vX.Y.Z-beta.N`; tag lain diabaikan app. Jangan memindahkan atau menghapus tag yang sudah dirilis
   (laptop yang ingin kembali ke versi itu membutuhkannya).
