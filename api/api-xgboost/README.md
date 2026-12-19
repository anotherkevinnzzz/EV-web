# EV Prediction API - XGBoost

Service ini berjalan mandiri dan hanya memuat model XGBoost (`model/xgb.ubj`).
`model/ensemble.json` menyimpan metadata preprocessing, fitur, kalibrasi, dan
metrik holdout yang dibutuhkan model.

## Menjalankan lokal

```powershell
uv sync --locked
$env:ALLOWED_ORIGINS = "http://localhost:5173,https://domain-frontend-anda"
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Alternatif instalasi menggunakan `pip install -r requirements.txt`, lalu jalankan
`uvicorn app.main:app --host 0.0.0.0 --port 8000`.

## Endpoint

- `GET /health` — status kesiapan model
- `GET /info` dan `GET /models` — ambang klasifikasi dan metrik holdout
- `GET /features` — skema fitur input
- `POST /predict` — prediksi satu data dalam format `{"features": {...}}`
- `POST /predict/batch` — prediksi beberapa data dalam `{"items": [...]}` (maksimal 1.000 baris)

Set `MODEL_DIR` bila artefak model disimpan di lokasi selain folder `model/`.
Untuk deployment terpisah, deploy isi folder ini dan atur `ALLOWED_ORIGINS`
ke origin frontend yang diizinkan.
