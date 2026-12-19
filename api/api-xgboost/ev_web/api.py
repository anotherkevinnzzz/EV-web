import logging
import time
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.config import ALLOWED_ORIGINS, DISPLAY_NAME, MODEL_DIR, MODEL_KEY, MODEL_NAME

from . import model as ev

log = logging.getLogger("uvicorn.error")
STATE: dict = {}


class Customer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    Age: int = Field(ge=25, le=69, title="Usia", description="Tahun")
    Annual_Income_USD: int = Field(ge=30_000, le=188_549, title="Pendapatan tahunan", description="USD per tahun")
    Daily_Commute_km: Annotated[float, AfterValidator(lambda value: round(value, 1))] = Field(
        ge=5,
        le=98.7,
        title="Jarak komuter harian",
        description="Km per hari, dibulatkan ke 0,1 km seperti data training",
    )
    Number_of_Cars_Owned: int = Field(ge=1, le=4, title="Jumlah mobil dimiliki")
    Charging_Stations_Near_Home: int = Field(ge=0, le=14, title="Stasiun charging dekat rumah")
    Charging_Stations_Near_Work: int = Field(ge=0, le=19, title="Stasiun charging dekat tempat kerja")
    Environmental_Concern_Level: int = Field(
        ge=1, le=5, title="Kepedulian lingkungan", description="Skala 1 (rendah) sampai 5 (tinggi)"
    )
    Gender: Literal["Female", "Male", "Other"] = Field(title="Gender")
    City_Type: Literal["Rural", "Suburban", "Urban"] = Field(title="Tipe wilayah tempat tinggal")
    Current_Car_Type: Literal["Hatchback", "SUV", "Sedan", "Truck"] = Field(title="Tipe mobil saat ini")
    Home_Charging_Possible: Literal["No", "Yes"] = Field(title="Bisa charging di rumah")
    Subsidy_Available: Literal["No", "Yes"] = Field(title="Subsidi EV tersedia")
    Range_Anxiety_Level: Literal["Low", "Medium", "High"] = Field(title="Kecemasan jarak tempuh")


class PredictRequest(BaseModel):
    model_name: str = Field(MODEL_NAME, description="Service ini hanya menyediakan XGBoost.")
    features: Customer


class BatchRequest(BaseModel):
    model_name: str = Field(MODEL_NAME, description="Service ini hanya menyediakan XGBoost.")
    items: list[Customer] = Field(min_length=1, max_length=1000)


class Prediction(BaseModel):
    model_name: str
    prediction: Literal[0, 1]
    prediction_label: Literal["No", "Yes"]
    probability: float = Field(description="P(Will_Buy_EV = Yes), setelah prior correction")
    threshold: float = Field(description="Ambang F1-optimal dari holdout")


FEATURES = [
    {
        "name": name,
        "label": properties["title"],
        "type": "select" if "enum" in properties else properties["type"],
        "required": True,
        "description": properties.get("description"),
        "min": properties.get("minimum"),
        "max": properties.get("maximum"),
        "options": [{"label": value, "value": value} for value in properties["enum"]]
        if "enum" in properties else None,
    }
    for name, properties in Customer.model_json_schema()["properties"].items()
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    STATE.update(ev.load_meta(MODEL_DIR))
    started = time.perf_counter()
    try:
        STATE[MODEL_KEY] = ev.load_model(MODEL_DIR, MODEL_KEY)
    except Exception:
        log.exception("Gagal memuat model %s; API berjalan degraded", DISPLAY_NAME)
    else:
        log.info("Model %s dimuat (%.1f s)", DISPLAY_NAME, time.perf_counter() - started)
    yield
    STATE.clear()


app = FastAPI(
    title="EV Purchase Prediction API - XGBoost",
    version="1.0.0",
    lifespan=lifespan,
    description="Prediksi minat membeli kendaraan listrik (Will_Buy_EV) dengan model XGBoost.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


def fail(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message})


def ready() -> bool:
    return MODEL_KEY in STATE


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    if all(error["loc"][:2] == ("body", "features") for error in errors):
        status, code, message = 422, "INVALID_FEATURES", "Periksa kembali input yang diberikan."
    else:
        status, code, message = 400, "INVALID_REQUEST", "Request tidak sesuai kontrak API."
    fields = [{"field": ".".join(map(str, error["loc"][1:])), "message": error["msg"]} for error in errors]
    return JSONResponse({"detail": {"code": code, "message": message, "errors": fields}}, status_code=status)


@app.get("/")
def root():
    return {"name": app.title, "version": app.version, "status": "running", "model": MODEL_NAME}


@app.get("/health")
def health():
    return {"status": "ok" if ready() else "degraded", "models": {MODEL_NAME: "ready" if ready() else "unavailable"}}


@app.get("/info")
def info():
    if not STATE:
        raise HTTPException(503, detail="Metadata model belum dimuat")
    return {
        "model": MODEL_NAME,
        "threshold": STATE["holdout"][DISPLAY_NAME]["Threshold"],
        "holdout": STATE["holdout"][DISPLAY_NAME],
        "trained_with": STATE.get("versions", {}),
    }


@app.get("/models")
def list_models():
    if not STATE:
        raise HTTPException(503, detail="Metadata model belum dimuat")
    return {
        "models": [{
            "name": MODEL_NAME,
            "display_name": DISPLAY_NAME,
            "available": ready(),
            "holdout_metrics": {
                key.lower().replace("-", "_"): value
                for key, value in STATE["holdout"][DISPLAY_NAME].items()
            },
        }],
        "artifact": {key: STATE.get(key) for key in ("commit", "created_at", "trained_on")},
    }


@app.get("/features")
def features():
    return {"features": FEATURES}


def _predict(features: Customer) -> Prediction:
    if not ready():
        raise fail(503, "MODEL_UNAVAILABLE", "Model XGBoost sedang tidak tersedia.")
    try:
        probability = float(ev.predict_proba(STATE, pd.DataFrame([features.model_dump()]), MODEL_KEY)[0])
    except Exception:
        log.exception("Inference %s gagal", DISPLAY_NAME)
        raise fail(500, "PREDICTION_ERROR", "Terjadi kesalahan saat menjalankan prediksi.") from None
    threshold = STATE["holdout"][DISPLAY_NAME]["Threshold"]
    label = int(probability >= threshold)
    return Prediction(
        model_name=MODEL_NAME,
        prediction=label,
        prediction_label="Yes" if label else "No",
        probability=probability,
        threshold=threshold,
    )


@app.post("/predict", response_model=Prediction)
def predict(request: PredictRequest) -> Prediction:
    if request.model_name != MODEL_NAME:
        raise fail(404, "MODEL_NOT_FOUND", f"Service ini hanya menyediakan model '{MODEL_NAME}'.")
    return _predict(request.features)


@app.post("/predict/batch", response_model=list[Prediction])
def predict_batch(request: BatchRequest) -> list[Prediction]:
    if request.model_name != MODEL_NAME:
        raise fail(404, "MODEL_NOT_FOUND", f"Service ini hanya menyediakan model '{MODEL_NAME}'.")
    return [_predict(item) for item in request.items]
