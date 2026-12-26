# Arsitektur PresensiLab

**Tujuan sistem** · Mencatat satu kehadiran per peserta aktif per hari di Laboratorium Robotika UM Buton. Setiap hari dimulai pukul 00.00 WITA. Pengelola dapat meninjau laporan dan peserta dapat melihat riwayatnya sendiri.

![Diagram komponen dan aliran data](arsitektur.svg)

[Diagram ukuran penuh](arsitektur.svg) · [Cara menjalankan dan menguji](../README.md)

## Lokasi pemrosesan

Rancangan awal menempatkan kamera, Flask, OpenCV dan satu berkas SQLite di komputer lab. Satu aplikasi Flask menangani akses, pengenalan dan presensi dalam modul terpisah. Untuk satu terminal, rancangan ini memudahkan pengujian tanpa server model tambahan. Pemrosesan gambar selesai sebelum transaksi SQLite dimulai sehingga waktu inferensi tidak memperpanjang kunci penulisan.

**Sudah berjalan** · API terminal, pemeriksaan token, aturan status, pencatatan waktu dan pencegahan duplikasi. Tes mengganti mesin pengenalan dengan objek yang mengembalikan ID sintetis atau alasan penolakan. Server biasa memakai `DisabledRecognizer`.

**Masih dirancang** · Aplikasi terminal, kamera, model pengenalan, penyimpanan referensi, login, pengelolaan akun dan laporan di server. GitHub Pages tetap menjalankan [demo proposal](../index.html) dengan data contoh. Server tidak mengimpor data atau peran dari `localStorage`.

## Alur pemindaian

```mermaid
flowchart TD
    A["Terminal meminta pemindaian"] --> B{"Token sah dan input kosong?"}
    B -->|Tidak| X["Tolak tanpa mencatat"]
    B -->|Ya| C["Ambil satu frame lokal"]
    C --> D{"YuNet menemukan tepat satu wajah?"}
    D -->|Tidak| X
    D -->|Ya| E["Selaraskan wajah dan ekstrak vektor SFace"]
    E --> F{"Satu kandidat memenuhi ambang?"}
    F -->|Tidak| X
    F -->|Ya| G{"Peserta aktif dan lima referensi lengkap?"}
    G -->|Tidak| X
    G -->|Ya| H{"Sudah hadir pada tanggal WITA ini?"}
    H -->|Ya| I["Pertahankan waktu masuk pertama"]
    H -->|Tidak| J["Simpan satu presensi di SQLite"]
```

### Batas antara pengenalan dan pencatatan

1. Aplikasi terminal tepercaya memicu pemindaian. Flask menolak ID, waktu dan peran yang dikirim melalui isi permintaan atau parameter URL.
2. Implementasi `Recognizer.identify()` nantinya mengambil gambar dari kamera lokal. Jika kamera sibuk atau gagal, kembalikan `unavailable`. Batasi satu pengambilan pada satu waktu.
3. YuNet mendeteksi wajah dan titik acuan. Nol atau beberapa wajah menghentikan proses. OpenCV menyelaraskan wajah tunggal sebelum SFace menghasilkan vektor.
4. Usulan awal untuk kalibrasi adalah menghitung kemiripan kosinus terhadap lima referensi setiap peserta, lalu menggunakan nilai tertinggi per peserta. Tolak hasil seri, di bawah ambang atau ambigu. Tetapkan ambang dan selisih minimum antara dua kandidat terbaik dengan data kalibrasi. Bekukan aturan sebelum uji akhir.
5. Mesin hanya mengembalikan ID atau alasan penolakan. Flask memakai jam server pada saat hasil diterima. SQLite memeriksa ulang status di dalam transaksi dan mempertahankan catatan pertama bila ada permintaan bersamaan.

## Kontrak API yang tersedia

`GET /health` melaporkan status proses API dan konfigurasi mesin. Endpoint ini tidak menguji kualitas model atau ketersediaan fisik kamera.

`POST /api/v1/terminal/scans` memakai header `Authorization: Bearer <token>` tanpa isi atau parameter. Aplikasi membaca `PRESENSILAB_TERMINAL_TOKEN` saat mulai. Token hanya untuk aplikasi lokal tepercaya. Jangan tanam token di HTML, JavaScript publik atau repo. Pada instalasi awal, ketiadaan token atau mesin menonaktifkan pencatatan.

| HTTP | Nilai bidang `result` | Efek |
| --- | --- | --- |
| 201 | `recorded` | Satu entri baru |
| 200 | `duplicate` | Waktu pertama dipertahankan |
| 400 | `unexpected_input` | Parameter atau isi permintaan ditolak |
| 401 | `unauthorized` | Token hilang atau salah saat token server dikonfigurasi |
| 422 | `no_face`, `multiple_faces`, `unknown`, `ineligible` | Tidak ada presensi baru |
| 503 | `unavailable` | Konfigurasi, kamera atau penyimpanan belum siap |

## Data dan aturan konsistensi

[Skema saat ini](../presensilab/schema.sql) berisi dua tabel. Kunci gabungan pada `attendance` mencegah duplikasi meski dua permintaan datang bersamaan. Tanggal lokal dihitung di zona `Asia/Makassar` dan waktu lengkap disimpan dalam UTC. Sebagai contoh, 15.59.59 UTC dan 16.00.00 UTC pada tanggal yang sama masuk ke dua hari WITA yang berbeda.

```mermaid
erDiagram
    participants ||--o{ attendance : memiliki
    participants {
        text id PK
        text status
        integer reference_count
    }
    attendance {
        text participant_id PK,FK
        text local_day PK
        text recorded_at_utc
    }
```

Saat ini `reference_count` hanya angka untuk simulasi. Belum ada tabel gambar atau vektor. Untuk tahap berikutnya, terapkan migrasi berikut sebelum mengaktifkan pendaftaran sungguhan.

| Entitas yang direncanakan | Relasi dan aturan |
| --- | --- |
| Akun | Username unik, hash kata sandi dan peran. Akun peserta terikat ke satu ID peserta unik. |
| Referensi wajah | Satu baris per peserta dan slot 1–5, dengan vektor terenkripsi dan versi model. Hitung kelengkapan dari lima slot valid dalam versi yang sama untuk menggantikan angka simulasi. |
| Persetujuan | Rekam versi pemberitahuan, waktu persetujuan dan pencabutan. Saat dicabut, hentikan pencocokan dan hapus referensi sesuai prosedur retensi. |
| Keterangan | Kaitkan catatan dengan peserta, tanggal WITA dan admin penulis. |
| Laporan dan baris laporan | Versi unik per jenis, periode dan kelompok. Simpan salinan isi saat terbit agar perubahan data kemudian tidak mengubah arsip. Catat pengelola dan waktu pemeriksaan. |

## Hak akses yang direncanakan

| Peran | Akses di server |
| --- | --- |
| Publik | Mengajukan pendaftaran dan membuka informasi proyek |
| Peserta | Membaca dashboard, riwayat dan laporan milik sendiri berdasarkan sesi |
| Administrator | Memeriksa pendaftaran, mengelola referensi dan status, melihat riwayat, memberi keterangan dan menerbitkan versi laporan |
| Pengelola lab | Membaca ringkasan dan riwayat lab, meninjau laporan terbit dan memberi status *Diketahui* |
| Perangkat terminal | Memicu pemindaian dan menerima hasil terbatas tanpa akses direktori peserta |

Pendaftaran dimulai dengan status `pending`. Admin memeriksa identitas, persetujuan dan lima referensi sebelum aktivasi. Peserta `inactive` tidak dapat mencatat kehadiran baru. Riwayat sebelumnya tetap tersedia untuk laporan sesuai masa simpan. Laporan harian, mingguan (Senin–Minggu) dan bulanan memakai batas waktu WITA.

## Urutan implementasi dan validasi

1. **Akun dan pendaftaran** · Tambahkan sesi, pemeriksaan peran pada server, persetujuan, penghapusan dan penyimpanan referensi dengan kunci di luar database. Uji bahwa peserta tidak dapat membaca riwayat orang lain.
2. **Terminal lokal** · Sambungkan kamera dan model melalui [kontrak pengenalan](../presensilab/recognition.py). Proses frame di memori dan jangan menulis foto, vektor atau token ke log. Uji kamera gagal, wajah tidak dikenal, beberapa wajah dan percobaan memakai foto. Pencocokan identitas saja belum membuktikan kehadiran fisik.
3. **Dashboard dan laporan** · Hubungkan tampilan lokal ke API berdasarkan sesi. Uji filter tanggal, isolasi data peserta, ekspor CSV, cetak dan pemeriksaan versi yang sudah terbit.
4. **Evaluasi penelitian** · Sesuai rancangan pada menu *Tentang proyek*, gunakan 20 peserta terdaftar dan 5 orang tidak terdaftar untuk kalibrasi. Uji akhir mencakup 20 terdaftar dan 10 tidak terdaftar dalam 9 kondisi dengan 3 pengulangan, total **810 percobaan**. Pisahkan data uji dari kalibrasi dan simpan hasil percobaan terpisah dari tabel kehadiran agar aturan satu kali sehari tidak menghilangkan pengulangan. Ukur salah terima, salah tolak, salah identifikasi dan waktu respons. Angka tersebut merupakan rencana pengujian.
