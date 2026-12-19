import json
from pathlib import Path

import numpy as np
import pandas as pd
from xgboost import Booster

TARGET = "Will_Buy_EV"
NUMERIC = [
    "Age", "Annual_Income_USD", "Daily_Commute_km", "Number_of_Cars_Owned",
    "Charging_Stations_Near_Home", "Charging_Stations_Near_Work", "Environmental_Concern_Level",
]
CATEGORIES = {
    "Gender": ["Female", "Male", "Other"],
    "City_Type": ["Rural", "Suburban", "Urban"],
    "Current_Car_Type": ["Hatchback", "SUV", "Sedan", "Truck"],
}
TO_INT = {
    "Home_Charging_Possible": {"No": 0, "Yes": 1},
    "Subsidy_Available": {"No": 0, "Yes": 1},
    "Range_Anxiety_Level": {"Low": 0, "Medium": 1, "High": 2},
}
FEATURES = NUMERIC + list(CATEGORIES) + list(TO_INT)
NUM_AS_CAT = [
    "Age", "Daily_Commute_km", "Number_of_Cars_Owned", "Charging_Stations_Near_Home",
    "Charging_Stations_Near_Work", "Environmental_Concern_Level",
]
MODEL_KEY = "xgb"


def prepare(df: pd.DataFrame, freq: dict) -> pd.DataFrame:
    X = df[FEATURES].copy()
    for col, mapping in TO_INT.items():
        X[col] = X[col].map(mapping)
    for col, categories in CATEGORIES.items():
        X[col] = pd.Categorical(X[col], categories=categories)
    bad = X.columns[X.isna().any()].tolist()
    if bad:
        raise ValueError(f"Nilai kosong/tidak dikenal di kolom: {bad}")

    stations = X["Charging_Stations_Near_Home"] + X["Charging_Stations_Near_Work"]
    X["Total_Charging_Stations"] = stations
    X["Income_per_Car"] = X["Annual_Income_USD"] / X["Number_of_Cars_Owned"]
    X["Concern_x_Subsidy"] = X["Environmental_Concern_Level"] * X["Subsidy_Available"]
    X["Income_x_Concern"] = X["Annual_Income_USD"] * X["Environmental_Concern_Level"]
    X["Anxiety_x_Commute"] = (X["Range_Anxiety_Level"] + 1) * X["Daily_Commute_km"]
    X["Commute_per_Station"] = X["Daily_Commute_km"] / (stations + 1)
    X["Charging_Access"] = (
        X["Home_Charging_Possible"]
        + (X["Charging_Stations_Near_Home"] > 0)
        + (X["Charging_Stations_Near_Work"] > 0)
    )
    X["Income_Clipped"] = (X["Annual_Income_USD"] <= 30_000).astype(int)
    X["Commute_Clipped"] = (X["Daily_Commute_km"] <= 5).astype(int)
    for col, counts in freq.items():
        X[f"{col}_freq"] = X[col].astype(float).map(counts).fillna(0)
    for col in NUM_AS_CAT:
        X[f"{col}_cat"] = X[col].astype(float).astype(str).astype(object)
    return X


def prior_correct(probabilities: np.ndarray, scale: float) -> np.ndarray:
    return probabilities / (probabilities + scale * (1 - probabilities))


def load_meta(model_dir) -> dict:
    metadata = json.loads((Path(model_dir) / "ensemble.json").read_text(encoding="utf-8"))
    metadata["freq"] = {
        col: pd.Series({float(value): count for value, count in counts.items()})
        for col, counts in metadata["freq"].items()
    }
    return metadata


def load_model(model_dir, name: str = MODEL_KEY) -> Booster:
    if name != MODEL_KEY:
        raise ValueError(f"Service ini hanya mendukung model '{MODEL_KEY}', bukan '{name}'")
    model = Booster(model_file=Path(model_dir) / "xgb.ubj")
    model.set_param({"device": "cpu"})
    return model


def load(model_dir) -> dict:
    return {**load_meta(model_dir), MODEL_KEY: load_model(model_dir, MODEL_KEY)}


def predict_proba(models: dict, df: pd.DataFrame, model: str = MODEL_KEY) -> np.ndarray:
    if model != MODEL_KEY:
        raise ValueError(f"Service ini hanya mendukung model '{MODEL_KEY}', bukan '{model}'")
    features = prepare(df, models["freq"])
    model_features = features[models["features"][MODEL_KEY]]
    raw_probabilities = models[MODEL_KEY].inplace_predict(model_features)
    return prior_correct(raw_probabilities, models["prior_scale"][MODEL_KEY])
