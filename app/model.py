"""Influencer Intel: how will a creator's next post do, compared with their usual posts?

Three gradient-boosted quantile models (10th, 50th, 90th percentile) predict the
log-ratio of a post's views to the creator's usual level. The 80% range is then
widened or narrowed on held-out newer posts (conformalized quantile regression).
Trained from scratch at start-up (a few seconds), so there are no pickle files.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from .config import CAL_POSTS, SEED
from .features import FEATURES


def _gbm(loss: str, q: float | None = None) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        loss=loss, quantile=q, learning_rate=0.02, max_iter=150, max_leaf_nodes=7,
        min_samples_leaf=80, l2_regularization=1.0, random_state=SEED, early_stopping=False)


class InfluencerIntel:
    def __init__(self, features: list | None = None):
        self.features = features or FEATURES

    def fit(self, table: pd.DataFrame) -> "InfluencerIntel":
        table = table.sort_values(["date", "post"])
        train, cal = table.iloc[:-CAL_POSTS], table.iloc[-CAL_POSTS:]
        y = lambda t: np.log1p(t["views"].values) - t["level"].values
        self.models = {q: _gbm("quantile", q).fit(train[self.features], y(train)) for q in (0.1, 0.5, 0.9)}
        # conformal correction: how far outside the raw band do newer posts fall?
        lo, _, hi = self._raw(cal)
        score = np.maximum(lo - y(cal), y(cal) - hi)
        k = min(1.0, np.ceil((len(score) + 1) * 0.8) / len(score))
        self.widen = float(np.quantile(score, k))
        self.eng = _gbm("absolute_error").fit(train[self.features], train["eng_rate"].values)
        return self

    def _raw(self, t: pd.DataFrame):
        X = t[self.features]
        preds = np.vstack([self.models[q].predict(X) for q in (0.1, 0.5, 0.9)])
        return tuple(np.sort(preds, axis=0))

    def predict(self, table: pd.DataFrame) -> pd.DataFrame:
        """Columns: low / mid / high views, usual views, expected engagement rate."""
        lo, mid, hi = self._raw(table)
        lo, hi = np.minimum(lo - self.widen, mid), np.maximum(hi + self.widen, mid)
        level = table["level"].values
        back = lambda z: np.expm1(np.maximum(level + z, 0))
        return pd.DataFrame({
            "low": back(lo), "mid": back(mid), "high": back(hi), "usual": back(0 * mid),
            "eng_rate": np.clip(self.eng.predict(table[self.features]), 0, 1),
        }, index=table.index)
