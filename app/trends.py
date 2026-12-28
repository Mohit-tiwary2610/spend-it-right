"""Trend Scout: which topics are likely to grow in the coming weeks?

Weekly series = the average, over creators who posted that week, of the share of
their posts on a topic (so one prolific channel cannot create a "trend"). A damped
Holt exponential smoothing forecasts the next four weeks.
"""
import numpy as np
import pandas as pd

from .data import split

HORIZON, WINDOW, MIN_CREATORS = 4, 26, 10


def holt_damped(y: np.ndarray, h: int = HORIZON, a: float = 0.3, b: float = 0.1, phi: float = 0.85) -> np.ndarray:
    level, trend = y[0], 0.0
    for v in y[1:]:
        prev = level
        level = a * v + (1 - a) * (level + phi * trend)
        trend = b * (level - prev) + (1 - b) * phi * trend
    return np.clip([level + trend * sum(phi ** i for i in range(1, k + 1)) for k in range(1, h + 1)], 0, 1)


def weekly_share(posts: pd.DataFrame, topic: str, as_of) -> pd.Series:
    p = posts[posts["date"] < pd.Timestamp(as_of)]
    week = ((pd.Timestamp(as_of) - p["date"]).dt.days - 1) // 7  # 0 = the latest full week
    hit = p["topics"].map(lambda s: topic in split(s)).astype(float)
    per = pd.DataFrame({"w": week, "c": p["creator"], "hit": hit}).groupby(["w", "c"])["hit"].mean()
    g = per.groupby("w").agg(["mean", "size"])
    g = g[(g["size"] >= MIN_CREATORS) & (g.index < WINDOW)]
    return g["mean"].sort_index(ascending=False)  # oldest first


class TrendScout:
    def __init__(self, posts: pd.DataFrame, as_of):
        self.posts, self.as_of, self._cache = posts, pd.Timestamp(as_of), {}

    def topic(self, topic: str) -> dict:
        if topic not in self._cache:
            y = weekly_share(self.posts, topic, self.as_of).values
            recent_start = self.as_of - pd.Timedelta(days=56)
            n = int(self.posts[(self.posts["date"] >= recent_start) & (self.posts["date"] < self.as_of)]["topics"]
                    .map(lambda s: topic in split(s)).sum())
            if len(y) < 8 or n < 10:
                out = {"topic": topic, "direction": "unclear", "change": 0.0, "posts": n, "series": []}
            else:
                now, nxt = float(np.mean(y[-8:])), float(np.mean(holt_damped(y)))
                change = (nxt - now) / max(now, 0.01)
                direction = "growing" if change > 0.12 else "fading" if change < -0.12 else "steady"
                out = {"topic": topic, "direction": direction, "change": round(change, 3), "posts": n,
                       "series": [round(float(v), 4) for v in y]}
            self._cache[topic] = out
        return self._cache[topic]

    def multiplier(self, topics: list) -> float:
        """Bounded nudge (at most +-15%) used for ranking only, never for reported views."""
        changes = [self.topic(t)["change"] for t in topics]
        return float(1 + np.clip(np.mean(changes) if changes else 0.0, -0.15, 0.15))


def backtest(posts: pd.DataFrame, topics: list, as_of, origins: int = 8) -> dict:
    """Mean absolute error of the 4-week forecast against two naive forecasts."""
    errs = {"holt": [], "last_week": [], "8_week_mean": []}
    for t in topics:
        y = weekly_share(posts, t, as_of).values
        for k in range(origins):
            end = len(y) - HORIZON - k
            if end < 10:
                break
            past, future = y[:end], y[end:end + HORIZON].mean()
            errs["holt"].append(abs(holt_damped(past).mean() - future))
            errs["last_week"].append(abs(past[-1] - future))
            errs["8_week_mean"].append(abs(past[-8:].mean() - future))
    return {k: round(float(np.mean(v)), 4) for k, v in errs.items() if v} | {"n": len(errs["holt"])}
