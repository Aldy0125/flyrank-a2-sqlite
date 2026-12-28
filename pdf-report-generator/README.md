# BE-08 — Pembuatan laporan penjualan PDF

Aplikasi Python mengambil 200 pesanan simulasi dari SQLite untuk enam produk. Setiap pesanan mencatat pengenal, pelanggan, produk, nilai transaksi, dan tanggal. FastAPI menerima permintaan laporan, lalu Playwright dan Chromium mengubah halaman HTML menjadi PDF di latar belakang.

![Halaman pertama laporan penjualan](docs/pdf-report-page1.png)

## Persiapan

Buka PowerShell di folder `pdf-report-generator`. Buat lingkungan virtual dan pasang pustaka beserta Chromium.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

```powershell
python -m pip install -r requirements.txt
playwright install chromium
```

Siapkan data contoh, lalu jalankan API melalui Uvicorn.

```powershell
python seed.py
```

```powershell
uvicorn main:app --reload --port 8000
```

Periksa `GET /health` dan bandingkan dengan respons yang diharapkan.

```powershell
curl.exe -i http://127.0.0.1:8000/health
```

```json
{"status":"ok"}
```

## Perhitungan dengan SQL

### Jumlah pesanan

```sql
SELECT COUNT(*) AS total_orders
FROM orders;
```

### Total pendapatan

```sql
SELECT ROUND(
    COALESCE(SUM(amount), 0),
    2
) AS total_revenue
FROM orders;
```

### Lima produk dengan pendapatan tertinggi

```sql
SELECT
    product,
    ROUND(SUM(amount), 2) AS revenue
FROM orders
GROUP BY product
ORDER BY revenue DESC, product ASC
LIMIT 5;
```

### Jumlah pesanan harian

Python menghitung batas tujuh hari terakhir dan mengirimkannya sebagai parameter SQL. Hari tanpa pesanan tetap ditampilkan dengan nilai nol.

```sql
SELECT
    date(created_at) AS day,
    COUNT(*) AS total_orders
FROM orders
WHERE date(created_at) BETWEEN ? AND ?
GROUP BY date(created_at)
ORDER BY day ASC;
```

## Membuat dan mengunduh laporan

### 1. Ajukan laporan melalui `POST /reports`

```powershell
curl.exe -i -X POST http://127.0.0.1:8000/reports
```

Untuk laporan baru, API mengembalikan HTTP `202 Accepted` beserta nomor laporan sebelum PDF selesai dibuat. Nomor bergantung pada isi basis data.

```json
{
  "id": 3,
  "status": "queued",
  "status_url": "/reports/3",
  "file": "/reports/3/file"
}
```

### 2. Periksa status melalui `GET /reports/{id}`

```powershell
curl.exe -i http://127.0.0.1:8000/reports/3
```

Jika status masih `queued`, ulangi pemeriksaan sampai `completed`. Respons lengkap memuat nomor laporan, waktu pembuatan dan penyelesaian, status, serta tautan unduh.

### 3. Unduh melalui `GET /reports/{id}/file`

Ganti angka `3` dengan nomor laporan dari API, lalu buka hasil unduhan.

```powershell
curl.exe -f -o verify-report.pdf http://127.0.0.1:8000/reports/3/file
```

```powershell
Start-Process .\verify-report.pdf
```

### 4. Buat ulang jika diperlukan

Secara bawaan, aplikasi memakai kembali laporan hari ini yang masih valid. Berkas selesai harus berada di folder laporan, berekstensi PDF dan memiliki awalan `%PDF-`. Pemeriksaan awal ini tidak menjamin seluruh isi PDF bebas kerusakan. Kirim `{"force": true}` untuk membuat laporan baru.

```powershell
curl.exe -i -X POST `
  -H "Content-Type: application/json" `
  -d '{"force":true}' `
  http://127.0.0.1:8000/reports
```

## Hasil pemeriksaan lokal

Saat pengembangan, pemeriksaan layanan menghasilkan HTTP 200. Laporan baru diterima dengan HTTP 202, berubah dari `queued` menjadi `completed`, lalu berhasil diunduh sebagai `application/pdf`. Pemakaian ulang dan pembuatan paksa berhasil diuji. Nomor yang tidak dikenal menghasilkan HTTP 404. Unduhan juga gagal jika berkas PDF hilang.

Seluruh kueri laporan dijalankan dalam satu transaksi baca SQLite agar ringkasan dan tabel pesanan berasal dari snapshot yang sama, termasuk jika data berubah saat laporan dibuat. Jalankan uji perhitungan, konkurensi, dan validasi berkas serta pemeriksaan sintaks dari folder proyek. Uji API memakai basis data sementara, klien HTTP dalam proses, dan renderer simulasi sehingga Chromium dan layanan eksternal tidak dijalankan.

```powershell
python -m pip install -r requirements.txt httpx2==2.18.2
python -m unittest -v test_report_data.py test_report_files.py
```

```powershell
python -m compileall main.py report_data.py report_renderer.py
```

## Struktur proyek

```text
pdf-report-generator/
├── docs/
│   └── pdf-report-page1.png
├── reports/
├── main.py
├── report_data.py
├── report_renderer.py
├── seed.py
├── check_db.py
├── test_report_data.py
├── requirements.txt
└── README.md
```

Simpan `report.db` dan PDF hasil pembuatan di komputer lokal. Gambar pratinjau di `docs/` disertakan sebagai dokumentasi.

## Batas penerapan

Tugas berjalan di dalam proses FastAPI. Jika aplikasi berhenti, tugas yang belum selesai bisa hilang. Antrean persisten, pemulihan setelah aplikasi dimulai ulang, penjadwalan, pengiriman tautan melalui surel, dan pemantauan kegagalan masih menjadi rencana pengembangan.
