from contextlib import asynccontextmanager
from typing import Union

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .config import ALLOWED_ORIGINS, DISPLAY_NAME, MODEL_NAME
from .predictor import Predictor
from .schemas import BatchIn, InputData, PredictRequest, PredictionOut

state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Model dimuat sekali saat server menyala
    state["predictor"] = Predictor()
    yield
    state.clear()


app = FastAPI(title="EV Prediction API - CatBoost", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?|https://.*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def health_check():
    return {"status": "ok", "service": "EV Prediction API", "model": MODEL_NAME}


@app.get("/health")
def health():
    return {"status": "ok", "models": {MODEL_NAME: "ready"}}


@app.get("/info")
def info():
    p: Predictor = state.get("predictor")
    if not p:
        raise HTTPException(status_code=503, detail="Model belum dimuat")
    return {
        "model": MODEL_NAME,
        "threshold": p.get_threshold(),
        "holdout": p.holdout.get(DISPLAY_NAME, {}),
        "trained_with": p.versions,
    }


@app.get("/models")
def list_models():
    p: Predictor = state.get("predictor")
    if not p:
        raise HTTPException(status_code=503, detail="Model belum dimuat")
    return {
        "models": [
            {
                "name": MODEL_NAME,
                "display_name": DISPLAY_NAME,
                "threshold": p.get_threshold(),
            }
        ]
    }


def _build_prediction(prob: float, label: int, threshold: float) -> PredictionOut:
    return PredictionOut(
        model_name=MODEL_NAME,
        probability=float(prob),
        prediction=int(label),
        prediction_label="Yes" if label == 1 else "No",
        threshold=float(threshold),
    )


@app.post("/predict", response_model=PredictionOut)
async def predict(payload: Union[PredictRequest, InputData]):
    p: Predictor = state.get("predictor")
    if not p:
        raise HTTPException(status_code=503, detail="Model belum siap")

    # Mendukung format langsung maupun envelope yang dipakai frontend.
    validated = payload.features if isinstance(payload, PredictRequest) else payload

    try:
        df = pd.DataFrame([validated.model_dump()])
        probs, labels, threshold = p.predict(df)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal memprediksi: {e}")

    return _build_prediction(probs[0], labels[0], threshold)


@app.post("/predict/batch", response_model=list[PredictionOut])
def predict_batch(batch: BatchIn):
    p: Predictor = state.get("predictor")
    if not p:
        raise HTTPException(status_code=503, detail="Model belum siap")

    try:
        df = pd.DataFrame([item.model_dump() for item in batch.items])
        probs, labels, threshold = p.predict(df)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal memprediksi: {e}")

    return [_build_prediction(prob, label, threshold) for prob, label in zip(probs, labels)]
