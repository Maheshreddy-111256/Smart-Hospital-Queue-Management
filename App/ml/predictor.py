"""Waiting-time prediction: feature prep, model loading and inference.

Training (management command `train_models`) and inference (Django views) both
use `prepare_features`, so the model always sees identical inputs.
"""
import json
import logging
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .transformers import IQRWinsorizer  # noqa: F401  (must be importable for unpickling)

log = logging.getLogger(__name__)

ML_DIR = Path(__file__).resolve().parent
ARTIFACT_DIR = ML_DIR / "artifacts"
DATA_PATH = ML_DIR / "data" / "hospital_waiting_time.csv"
PROFILE_PATH = ARTIFACT_DIR / "model_profile.json"

MODEL_FILES = {
    "xgboost": "xgboost_model.joblib",
    "random_forest": "random_forest_model.joblib",
}
MODEL_LABELS = {"xgboost": "XGBoost", "random_forest": "Random Forest"}

# ---- Allowed form values (match the categories in the training dataset) -------------
GENDERS = ["Male", "Female", "Other"]
PATIENT_TYPES = ["Outpatient", "Emergency"]
DEPARTMENTS = [
    "Cardiology", "Dermatology", "Emergency", "ENT", "Gastroenterology",
    "General Medicine", "Neurology", "Orthopedics", "Pediatrics", "Pulmonology",
]

# Sanity limits for user input: (label, min, max, default). Defaults are the dataset medians.
NUMERIC_FIELDS = {
    "age":                   ("Patient age", 0, 120, 42),
    "triage_level":          ("Triage level", 1, 5, 4),
    "severity":              ("Patient severity", 1, 5, 4),
    "queue_length":          ("Patients in queue", 0, 200, 22),
    "doctors_available":     ("Available doctors", 1, 50, 5),
    "nurses_available":      ("Available nurses", 0, 100, 13),
    "occupancy":             ("Hospital occupancy (%)", 0, 100, 73),
    "consultation_duration": ("Consultation duration (min)", 1, 180, 21),
    "previous_wait":         ("Previous patient waiting time (min)", 0, 300, 32),
}

# Waiting-time bands used for the traffic-light label on the result card.
WAIT_BANDS = [
    (20, "Short", "success"),
    (40, "Moderate", "info"),
    (60, "Long", "warning"),
    (float("inf"), "Very long", "danger"),
]


def wait_band(minutes):
    for limit, label, colour in WAIT_BANDS:
        if minutes < limit:
            return label, colour


# ---- Feature preparation (identical to the notebook's `prepare_features`) -----------
def prepare_features(raw: pd.DataFrame) -> pd.DataFrame:
    out = raw.drop(columns=["Patient ID", "Day of Week", "Waiting Time"], errors="ignore").copy()
    dt = pd.to_datetime(out.pop("Arrival Time"), errors="coerce")
    out["Arrival Hour"] = dt.dt.hour
    out["Arrival Day of Week"] = dt.dt.dayofweek
    out["Arrival Month"] = dt.dt.month
    return out


def inputs_to_frame(clean: dict) -> pd.DataFrame:
    """Turn validated form values into the raw one-row frame the pipeline expects."""
    return pd.DataFrame([{
        "Patient Age": clean["age"],
        "Gender": clean["gender"],
        "Patient Type": clean["patient_type"],
        "Triage Level": clean["triage_level"],
        "Arrival Time": clean["arrival_time"],
        "Hospital Department": clean["department"],
        "Number of Patients in Queue": clean["queue_length"],
        "Number of Available Doctors": clean["doctors_available"],
        "Number of Available Nurses": clean["nurses_available"],
        "Patient Severity": clean["severity"],
        "Current Hospital Occupancy": clean["occupancy"],
        "Consultation Duration": clean["consultation_duration"],
        "Previous Patient Waiting Time": clean["previous_wait"],
    }])


# ---- Model loading -------------------------------------------------------------------
class ModelUnavailable(RuntimeError):
    """Raised when a model file is missing or cannot be loaded."""


@lru_cache(maxsize=None)
def load_artifact(key: str) -> dict:
    path = ARTIFACT_DIR / MODEL_FILES[key]
    if not path.exists():
        raise ModelUnavailable(
            f"{MODEL_LABELS[key]} model file not found. Run: python manage.py train_models"
        )
    try:
        return joblib.load(path)
    except Exception as exc:  # version mismatch etc.
        log.exception("Could not load %s", path)
        raise ModelUnavailable(
            f"{MODEL_LABELS[key]} model could not be loaded ({exc.__class__.__name__}). "
            "Re-create it in this environment with: python manage.py train_models"
        ) from exc


def predict_minutes(pipeline, features: pd.DataFrame) -> np.ndarray:
    """Models are trained on log1p(target): invert with expm1 and clip at 0."""
    return np.clip(np.expm1(pipeline.predict(features)), 0.0, None)


def predict_all(clean: dict) -> dict:
    """Return {'xgboost': minutes, 'random_forest': minutes}. A model that fails -> None."""
    features = prepare_features(inputs_to_frame(clean))
    results, errors = {}, {}
    for key in MODEL_FILES:
        try:
            art = load_artifact(key)
            results[key] = round(float(predict_minutes(art["pipeline"], features)[0]), 1)
        except ModelUnavailable as exc:
            results[key], errors[key] = None, str(exc)
    return {"predictions": results, "errors": errors}


def load_profile() -> dict:
    """Metrics + feature importances written by `train_models` (empty dict if not trained yet)."""
    if PROFILE_PATH.exists():
        return json.loads(PROFILE_PATH.read_text())
    return {}
