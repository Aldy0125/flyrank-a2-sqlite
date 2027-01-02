# API tugas dan klasifikasi pesan bantuan

Proyek BE-07 selama magang Backend AI Engineering di FlyRank AI menggabungkan dua fungsi. Pengguna bisa membuat, membaca, mengubah, dan menghapus tugas di SQLite. Melalui rute lain, pengguna dapat meminta AI mengelompokkan pesan bantuan.

FastAPI menerima permintaan, lalu Pydantic memeriksa data. Jika tugas tidak ditemukan, API mengembalikan HTTP 404. Untuk GET, PUT, dan DELETE pada `/tasks/{task_id}`, ID harus berupa bilangan bulat positif hingga 9.223.372.036.854.775.807 (batas SQLite INTEGER); ID di luar rentang atau bukan bilangan bulat menghasilkan HTTP 400 sebelum kueri basis data.

## Menguji `POST /ai/classify`

Kirim hanya kolom `text` berisi 1–2.000 karakter.

```json
{
  "text": "I was charged twice for my subscription."
}
```

Contoh respons berikut dapat berbeda dari prediksi model sebenarnya.

```json
{
  "category": "billing",
  "urgency": "high",
  "confidence": 0.95,
  "reason": "Customer reports being charged twice for their subscription."
}
```

| Kolom | Arti dan nilai yang diterima |
|---|---|
| `category` | Kategori pesan berupa `billing`, `bug`, `feature`, atau `other` |
| `urgency` | Prioritas berupa `low`, `normal`, atau `high` |
| `confidence` | Tingkat keyakinan dari 0,0 sampai 1,0 |
| `reason` | Alasan singkat |

Pydantic memeriksa struktur keluaran. Aplikasi membatasi waktu tunggu dan percobaan ulang jaringan serta menyediakan satu kesempatan untuk memperbaiki format jawaban model. Permintaan ke layanan AI dapat dinonaktifkan.

## Pemasangan

Gunakan Python 3.10 atau lebih baru, FastAPI, Uvicorn, SQLite, Pydantic, python-dotenv, dan SDK Python yang kompatibel dengan OpenAI. Pasang pustaka lalu salin contoh pengaturan lokal.

```powershell
python -m pip install -r requirements.txt
```

```powershell
Copy-Item .env.example .env
```

Ubah `.env` di komputer sendiri. Ganti `your_actual_key` dengan kunci OpenRouter dan jangan unggah berkas tersebut ke Git.

```text
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=your_actual_key
LLM_MODEL=openrouter/free
LLM_STUB=1
AI_ENABLED=false
```

Pengaturan tadi menggunakan respons simulasi lokal. Untuk menghubungi penyedia AI secara langsung, gunakan pengaturan berikut dan pilih model yang tersedia di OpenRouter.

```text
LLM_STUB=0
AI_ENABLED=true
```

## Menjalankan API

```powershell
python -m uvicorn main:app --reload
```

Buka [dokumentasi interaktif](http://127.0.0.1:8000/docs), pilih `POST /ai/classify`, lalu tekan **Try it out**.

## Pengujian dan evaluasi

Jalankan uji unit.

```powershell
python -m unittest discover -s tests -v
```

Jalankan evaluasi lokal dengan kumpulan contoh JSON.

```powershell
python tests/evaluate_ai.py
```

Perintah berikut menghubungi penyedia AI dan dapat menghabiskan kredit API.

```powershell
python tests/evaluate_ai.py --live
```

Berkas `tests/eval-results.json` mencatat mode evaluasi, jumlah kasus, prediksi benar, akurasi, dan hasil per kasus. Ketentuan masukan dan keluaran ada di `JOB-CARD.md`. Instruksi model ada di `prompts/classify_v1.txt`.

## Struktur proyek

```text
flyrank-a2-sqlite/
├── main.py
├── ai_routes.py
├── ai_service.py
├── prompts/
│   └── classify_v1.txt
├── tests/
│   ├── eval_cases.json
│   ├── eval-results.json
│   ├── evaluate_ai.py
│   └── test_ai_endpoint.py
├── .env.example
├── .gitignore
├── JOB-CARD.md
├── requirements.txt
├── README.md
├── database-tasks.png
└── sql-query-result.png
```

Aplikasi membuat basis data SQLite secara lokal. Tiga tugas contoh hanya ditambahkan saat tabel tugas pertama kali dibuat. Jika semua tugas dihapus, daftar tetap kosong setelah aplikasi dijalankan ulang. Simpan berkas basis data dan nilai rahasia di luar Git.

## Bukti pengujian SQLite

![Tabel tugas SQLite](database-tasks.png)

```sql
SELECT id, title, done
FROM tasks
ORDER BY id;
```

[Lihat hasil kueri SQL](sql-query-result.png)

**Pembuat** — Aldy Putra Manurung
