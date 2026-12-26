# PresensiLab

Sistem presensi wajah untuk Laboratorium Robotika UM Buton. Ada dua bagian yang bisa dijalankan secara terpisah.

- **Demo tampilan** di [index.html](index.html) menyimulasikan empat peran, terminal dan laporan dengan data di browser.
- **Backend lokal** menjalankan API Flask dan aturan presensi di SQLite. Pengujian memasok hasil pengenalan sintetis. Kamera, YuNet, SFace, login pengguna dan sinkronisasi dashboard masih dalam rancangan.

[Arsitektur, hak akses dan model data](docs/arsitektur.md) · [Buka diagram SVG](docs/arsitektur.svg)

![Arsitektur PresensiLab](docs/arsitektur.svg)

## Coba demo

Buka `index.html` langsung di browser. Gunakan identitas dan kata sandi fiktif. Pilihan peran hanya mengubah tampilan. Data demo tetap di browser.

## Jalankan backend lokal

Gunakan Python 3.11 atau lebih baru dari direktori utama repo. Buat lingkungan virtual dengan `python -m venv .venv`, lalu aktifkan dengan `.venv\Scripts\Activate.ps1` di PowerShell atau `source .venv/bin/activate` di Bash.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m flask --app presensilab run --host 127.0.0.1
```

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
