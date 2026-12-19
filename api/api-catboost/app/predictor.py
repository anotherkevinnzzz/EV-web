import numpy as np
import pandas as pd
from ev_web import model as ev

from .config import DISPLAY_NAME, MODEL_DIR, MODEL_KEY


class Predictor:
    """Predictor khusus satu model (CatBoost, file cat.cbm).

    Memakai pipeline feature engineering dan prior correction dari ev_web.model,
    tetapi selalu memanggil model 'cat' saja.
    """

    def __init__(self):
        self.state = ev.load(MODEL_DIR)
        self.threshold = float(self.state.get("threshold", 0.5))
        self.holdout = self.state.get("holdout", {})
        self.versions = self.state.get("versions", {})
        self.features = self.state.get("features", {})

    def get_threshold(self) -> float:
        return float(self.holdout.get(DISPLAY_NAME, {}).get("Threshold", self.threshold))

    def predict_proba(self, raw: pd.DataFrame) -> np.ndarray:
        return ev.predict_proba(self.state, raw, model=MODEL_KEY)

    def predict(self, raw: pd.DataFrame):
        probs = self.predict_proba(raw)
        threshold = self.get_threshold()
        labels = (probs >= threshold).astype(int)
        return probs, labels, threshold
