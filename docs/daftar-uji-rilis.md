# Daftar uji rilis

Dijalankan di laptop pemilik (beta) **sebelum** sebuah versi dinaikkan ke saluran stabil untuk tim.
Tes otomatis di GitHub tidak punya GPU, AI sungguhan, maupun akses YouTube; daftar ini menutup celah itu.
Perkiraan waktu: ±10 menit (belum termasuk menunggu render).

| # | Cek | Lulus bila |
|---|-----|-----------|
| 1 | Tes GPU (`tes-gpu.bat`, nanti tombol Tes GPU) | Transkripsi memakai GPU, tidak jatuh ke prosesor |
| 2 | Video nyata baru ±10 menit, transkripsi lokal | Selesai, perkiraan jam selesai meleset < 1 menit |
| 3 | Pilih klip mode Otomatis dengan AI asli | Kandidat muncul, ada judul, caption, hashtag |
| 4 | Daftar permintaan (template tim) | Judul dipakai apa adanya, waktu terbaca benar |
| 5 | Render 2 klip (1 orang dan 2 orang) | Video diputar normal, judul + teaser + subtitle benar, NVENC terpakai |
| 6 | Proyek lama dibuka | Terbuka tanpa diproses ulang, klip lama masih bisa diputar |
| 7 | Link YouTube pendek milik sendiri | Terunduh; bila gagal, pesan menyarankan Update yt-dlp |
| 8 | Update dari versi sebelumnya lalu "Kembali ke versi sebelumnya" | Data proyek, kunci API, pengaturan tetap utuh |
| 9 | Pengaturan > Pemakaian AI setelah cek no. 3 | Panggilan pilih klip, teaser, juri tercatat di proyek yang benar; token wajar; biaya Rp mendekati tagihan di konsol penyedia |

Catat hasilnya di PR rilis (centang per nomor). Satu saja gagal = jangan naikkan ke stabil.
