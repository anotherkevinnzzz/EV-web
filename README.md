# EV-web

Saya membuat proyek ini untuk melihat faktor yang berhubungan dengan minat membeli
mobil listrik dan mencoba memprediksi minat tersebut dari data calon pembeli.
Di dalamnya ada website untuk melihat ringkasan data dan mencoba prediksi, serta
API yang menjalankan model machine learning.

## Isi proyek

```text
data/raw/                 Data pembelian kendaraan listrik
notebook/main.ipynb       Analisis data dan proses training model
model/                    Model, metadata, dan hasil evaluasi
frontend/                 Website React untuk dashboard dan prediksi
api/api-catboost/         API mandiri yang menggunakan model CatBoost
api/api-xgboost/          API mandiri yang menggunakan model XGBoost
tests/                    Pengujian API utama
```

Folder `api/api-catboost` dan `api/api-xgboost` berisi service terpisah. Masing-masing
punya dependensi dan artefak model sendiri. Frontend dapat diarahkan ke API yang
sedang dijalankan atau ke URL API hasil deployment.

## Menjalankan website

Pastikan Node.js dan npm sudah terpasang. Dari folder proyek:

```powershell
cd frontend
npm ci
$env:VITE_API_BASE_URL = "http://127.0.0.1:8000"
npm run dev
```

Buka alamat yang ditampilkan Vite, biasanya `http://localhost:5173`.
Variabel `VITE_API_BASE_URL` menunjuk ke alamat API. Kalau tidak diatur, website
menggunakan API default yang tercantum di `frontend/src/services/api.js`.

## Menjalankan API XGBoost

Buka terminal baru dari folder proyek, lalu jalankan:

```powershell
cd api\api-xgboost
uv sync --locked
$env:ALLOWED_ORIGINS = "http://localhost:5173"
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

API akan memuat model dari folder `api/api-xgboost/model`. Untuk mengecek status,
buka `http://127.0.0.1:8000/health`. Dokumentasi endpoint tersedia di
`http://127.0.0.1:8000/docs`.

Frontend mengirim permintaan prediksi dengan pilihan model. Saat memakai API
XGBoost ini, pilih **XGBoost**; service ini tidak menjalankan CatBoost atau
ensemble.

## Menjalankan API CatBoost

CatBoost juga dapat dijalankan terpisah. Buka terminal lain dari folder proyek:

```powershell
cd api\api-catboost
uv sync --locked
$env:ALLOWED_ORIGINS = "http://localhost:5173"
uv run uvicorn app.main:app --host 0.0.0.0 --port 8001
```

Atur `VITE_API_BASE_URL` ke alamat service yang ingin dipakai sebelum menjalankan
frontend. Ganti port API bila 8000 atau 8001 sedang digunakan. Kedua service perlu
diatur satu per satu; menjalankan salah satunya tidak otomatis menjalankan yang
lain.

## Menjalankan test

Test API utama berada di folder `tests/` dan menggunakan dependensi proyek Python
di root:

```powershell
$env:PYTHONPATH = "frontend\src"
uv sync
uv run pytest
Remove-Item Env:PYTHONPATH
```

Untuk catatan endpoint API utama dan deployment yang sudah ada, lihat
[BACKEND.md](BACKEND.md).
