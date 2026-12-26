"""Train Random Forest and XGBoost exactly as in Hospital_Waiting_Time.ipynb and save both.

Usage:  python manage.py train_models
Outputs (App/ml/artifacts/):  xgboost_model.joblib, random_forest_model.joblib,
                              model_profile.json  (metrics + feature importances)
"""
import json

import joblib
import numpy as np
import pandas as pd
from django.core.management.base import BaseCommand
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from xgboost import XGBRegressor

from App.ml.predictor import (ARTIFACT_DIR, DATA_PATH, MODEL_FILES, MODEL_LABELS,
                              PROFILE_PATH, predict_minutes, prepare_features)
from App.ml.transformers import IQRWinsorizer


def evaluate(y_true, y_pred):
    y_true, y_pred = np.asarray(y_true, float), np.asarray(y_pred, float)
    return {
        "MAE": mean_absolute_error(y_true, y_pred),
        "MSE": mean_squared_error(y_true, y_pred),
        "RMSE": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "R2": r2_score(y_true, y_pred),
        "Within10": float(np.mean(np.abs(y_true - y_pred) <= 10) * 100),
        "Within5": float(np.mean(np.abs(y_true - y_pred) <= 5) * 100),
    }


def make_pipeline(regressor, num_cols, cat_cols):
    pre = ColumnTransformer([
        ("num", Pipeline([("winsor", IQRWinsorizer(factor=1.5, use_quantiles=False)),
                          ("imputer", SimpleImputer(strategy="median"))]), num_cols),
        ("cat", Pipeline([("imputer", SimpleImputer(strategy="most_frequent")),
                          ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]), cat_cols),
    ])
    return Pipeline([("preprocess", pre), ("model", regressor)])


def build_models(num_cols, cat_cols):
    return {
        "random_forest": make_pipeline(RandomForestRegressor(
            n_estimators=400, max_depth=18, min_samples_leaf=3, min_samples_split=6,
            max_features="sqrt", random_state=42, n_jobs=-1), num_cols, cat_cols),
        "xgboost": make_pipeline(XGBRegressor(
            n_estimators=800, max_depth=6, learning_rate=0.04, subsample=0.85,
            colsample_bytree=0.85, min_child_weight=4, reg_alpha=0.5, reg_lambda=2.0,
            objective="reg:squarederror", random_state=42, tree_method="hist", n_jobs=4),
            num_cols, cat_cols),
    }


def feature_importance(pipeline, cat_cols):
    """Sum one-hot columns back to their original feature and normalise to 100%."""
    names = pipeline.named_steps["preprocess"].get_feature_names_out()
    imp = pipeline.named_steps["model"].feature_importances_
    totals = {}
    for name, value in zip(names, imp):
        name = name.split("__", 1)[1]
        for col in cat_cols:
            if name.startswith(col + "_"):
                name = col
                break
        totals[name] = totals.get(name, 0.0) + float(value)
    s = sum(totals.values()) or 1.0
    return dict(sorted(((k, v / s * 100) for k, v in totals.items()), key=lambda kv: -kv[1]))


class Command(BaseCommand):
    help = "Train Random Forest + XGBoost on the hospital waiting-time dataset and save them."

    def handle(self, *args, **opts):
        data = pd.read_csv(DATA_PATH).drop_duplicates().copy()
        X, y = prepare_features(data), data["Waiting Time"].astype(float)

        # Same splits and seeds as the notebook: 64% train / 16% validation / 20% test.
        X_build, X_test, y_build, y_test = train_test_split(X, y, test_size=0.20, random_state=42)
        X_train, X_val, y_train, y_val = train_test_split(X_build, y_build, test_size=0.20, random_state=42)
        num_cols = X_train.select_dtypes(include="number").columns.tolist()
        cat_cols = X_train.select_dtypes(exclude="number").columns.tolist()

        cap = float(y_train.quantile(0.99))
        y_train_log = np.log1p(y_train.clip(upper=cap))
        y_build_log = np.log1p(y_build.clip(upper=cap))

        models = build_models(num_cols, cat_cols)
        profile = {"target_cap": cap, "train_rows": len(X_train), "validation_rows": len(X_val),
                   "test_rows": len(X_test), "models": {}}
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

        for key, pipe in models.items():
            # 1) fit on train -> validation score (used for model selection in the notebook)
            pipe.fit(X_train, y_train_log)
            val = evaluate(y_val, predict_minutes(pipe, X_val))
            # 2) refit on train+validation -> untouched test score (this is what gets saved)
            pipe.fit(X_build, y_build_log)
            test = evaluate(y_test, predict_minutes(pipe, X_test))

            joblib.dump({
                "pipeline": pipe, "model_name": MODEL_LABELS[key], "target_cap": cap,
                "num_cols": num_cols, "cat_cols": cat_cols, "log_target": True,
                "test_metrics": test,
            }, ARTIFACT_DIR / MODEL_FILES[key], compress=3)  # compress: RF is ~76 MB raw

            profile["models"][key] = {
                "label": MODEL_LABELS[key], "validation": val, "test": test,
                "importance": feature_importance(pipe, cat_cols),
            }
            self.stdout.write(self.style.SUCCESS(
                f"{MODEL_LABELS[key]:14s} validation MAE {val['MAE']:.4f} | "
                f"test MAE {test['MAE']:.4f}  R2 {test['R2']:.4f}  within 5 min {test['Within5']:.1f}%"))

        profile["best_model"] = min(profile["models"], key=lambda k: profile["models"][k]["validation"]["MAE"])
        PROFILE_PATH.write_text(json.dumps(profile, indent=2))
        self.stdout.write(self.style.SUCCESS(f"Saved models + profile to {ARTIFACT_DIR}"))
