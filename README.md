# PresensiLab

Sistem presensi wajah untuk Laboratorium Robotika UM Buton. Ada dua bagian yang bisa dijalankan secara terpisah.

- **Demo tampilan** di [index.html](index.html) menyimulasikan empat peran, terminal dan laporan dengan data di browser.
- **Portal lokal** menyediakan pendaftaran, login, pemeriksaan identitas oleh admin dan riwayat sesuai peran. Flask menyimpan data di SQLite. Pengujian API terminal memakai hasil pengenalan sintetis. Kamera, YuNet, SFace dan laporan berkala belum terhubung.

[Arsitektur, hak akses dan model data](docs/arsitektur.md) · [Buka diagram SVG](docs/arsitektur.svg)

![Arsitektur PresensiLab](docs/arsitektur.svg)

## Coba demo

Buka `index.html` langsung di browser. Gunakan identitas dan kata sandi fiktif. Pilihan peran hanya mengubah tampilan. Data demo tetap di browser.

## Jalankan backend lokal

Gunakan Python 3.11 atau lebih baru dari direktori utama repo. Buat lingkungan virtual dengan `python -m venv .venv`, lalu aktifkan dengan `.venv\Scripts\Activate.ps1` di PowerShell atau `source .venv/bin/activate` di Bash.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m flask --app presensilab create-staff admin adminlab
python -m flask --app presensilab create-staff manager pengelola
python -m flask --app presensilab run --host 127.0.0.1
```

Jalankan kedua perintah `create-staff` hanya saat membuat akun staf baru. Masukkan kata sandi uji 12–128 karakter saat diminta. Username terdiri dari 3–40 huruf Latin, angka, titik, garis bawah atau tanda hubung. Tidak ada akun atau kata sandi bawaan.

### Coba portal

1. Buka [portal lokal](http://127.0.0.1:5000/masuk) dan pilih **Daftar peserta**. Gunakan data fiktif.
2. Masuk dengan akun baru untuk melihat status pendaftaran. Keluar, lalu masuk dengan akun admin.
3. Pilih **Peserta** dan periksa data sebelum menekan **Verifikasi**. Akun tetap menunggu hingga tersedia lima referensi. Tahap pengambilan wajah belum diimplementasikan. Tes otomatis menyimulasikan kelengkapan referensi untuk memeriksa aktivasi dan penonaktifan.
4. Masuk sebagai pengelola untuk melihat riwayat lab tanpa akses pengelolaan peserta. Database baru memiliki riwayat kosong.

[Aturan sesi dan hak akses](docs/arsitektur.md#portal-lokal) · [Kode portal](presensilab/portal.py) · [Tes portal](tests/test_portal.py)

### Coba API terminal

Buka [status API](http://127.0.0.1:5000/health). Nilai awal `{"api":"ok","recognition":"disabled"}` berarti Flask berjalan dan kamera belum aktif. Tes memakai database sementara. Server membuat `instance/terminal.sqlite3` saat dijalankan.

Untuk mencoba alur sukses, jalankan tes. Tanpa mesin pengenalan, permintaan pindai ke server selalu gagal secara aman. Jangan masukkan data biometrik atau kredensial nyata. Pertahankan server pengembangan di komputer lokal dan jangan sajikan seluruh direktori repo melalui server berkas statis.

## Peta kode

| Lokasi | Tanggung jawab |
| --- | --- |
| [presensilab/__init__.py](presensilab/__init__.py) | Membuat aplikasi, memeriksa token terminal dan memetakan hasil ke HTTP |
| [presensilab/recognition.py](presensilab/recognition.py) | Mendefinisikan kontrak pengenalan dan kondisi penolakan |
| [presensilab/attendance.py](presensilab/attendance.py) | Menentukan tanggal WITA dan mencatat kehadiran dalam transaksi |
| [presensilab/schema.sql](presensilab/schema.sql) | Menetapkan relasi dan batasan data |
| [tests/test_terminal.py](tests/test_terminal.py) | Menguji API sampai SQLite dengan hasil pengenalan sintetis |
