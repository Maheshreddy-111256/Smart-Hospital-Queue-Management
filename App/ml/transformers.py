"""Custom scikit-learn transformer used by the waiting-time pipelines.

IMPORTANT: this class lives in an importable module (not inside the notebook)
so that joblib/pickle can find it again when Django loads the saved model.
If you retrain in the notebook, do `from App.ml.transformers import IQRWinsorizer`
instead of redefining the class in the notebook.
"""
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin


class IQRWinsorizer(BaseEstimator, TransformerMixin):
    """Cap numeric columns at train-fitted IQR fences (or quantile fences).

    Fitted only on training data to avoid leakage.
    """

    def __init__(self, factor=1.5, lower_q=0.01, upper_q=0.99, use_quantiles=False):
        self.factor = factor
        self.lower_q = lower_q
        self.upper_q = upper_q
        self.use_quantiles = use_quantiles

    def fit(self, X, y=None):
        X = pd.DataFrame(X)
        self.bounds_ = {}
        for col in X.columns:
            s = pd.to_numeric(X[col], errors="coerce")
            if self.use_quantiles:
                lo = s.quantile(self.lower_q)
                hi = s.quantile(self.upper_q)
            else:
                q1, q3 = s.quantile(0.25), s.quantile(0.75)
                iqr = q3 - q1
                lo = q1 - self.factor * iqr
                hi = q3 + self.factor * iqr
            self.bounds_[col] = (float(lo), float(hi))
        return self

    def transform(self, X):
        X = pd.DataFrame(X).copy()
        for col, (lo, hi) in self.bounds_.items():
            if col in X.columns:
                X[col] = pd.to_numeric(X[col], errors="coerce").clip(lo, hi)
        return X

    def get_feature_names_out(self, input_features=None):
        return np.asarray(input_features if input_features is not None else list(self.bounds_.keys()))
