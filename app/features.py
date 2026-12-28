"""Features built only from what was known before a post went live.

Two caveats that the report repeats: view counts of *earlier* posts, and follower
counts, were recorded on the snapshot date, not on the day of the post.
"""
import numpy as np
import pandas as pd

from .config import MIN_HISTORY, RECENT
from .data import split

TOPIC_FEATURES = ["phones", "gadgets", "ai", "coding", "career", "fashion", "student", "makeup",
                  "lifestyle", "gaming", "skincare", "haircare", "laptops", "grooming", "fitness"]
CATEGORIES = ["beauty", "fashion", "lifestyle", "mens-fashion", "mens-lifestyle", "gadgets", "coding"]

FEATURES = (["level", "spread", "mean_gap", "momentum", "n_prior", "n_same_format", "days_since",
             "per_week", "short_share", "is_short", "log_duration", "topic_familiarity",
             "topic_lift", "topic_trend", "log_followers", "category"]
            + [f"t_{t}" for t in TOPIC_FEATURES])


class History:
    """A creator's earlier posts, kept as arrays so features are quick to compute."""

    def __init__(self, posts: pd.DataFrame):
        self.by_creator = {}
        for cid, g in posts.sort_values(["date", "post"]).groupby("creator", sort=False):
            self.by_creator[cid] = {
                "date": g["date"].values.astype("datetime64[D]"),
                "logv": np.log1p(g["views"].values.astype(float)),
                "short": g["is_short"].values.astype(int),
                "topics": [split(t) for t in g["topics"]],
            }
        # per-topic (day, log views relative to that creator's own earlier median)
        rows = []
        for h in self.by_creator.values():
            for i in range(MIN_HISTORY, len(h["logv"])):
                lift = h["logv"][i] - np.median(h["logv"][max(0, i - RECENT):i])
                rows += [(t, h["date"][i], lift) for t in h["topics"][i]]
        self.topic = {}
        for t, g in pd.DataFrame(rows, columns=["t", "d", "lift"]).groupby("t"):
            g = g.sort_values("d")
            self.topic[t] = (g["d"].values.astype("datetime64[D]"), g["lift"].values)

    def topic_trend(self, topics: set, day: np.datetime64, window: int = 45) -> float:
        vals = []
        for t in topics:
            if t not in self.topic:
                continue
            d, lift = self.topic[t]
            lo, hi = np.searchsorted(d, [day - np.timedelta64(window, "D"), day])
            if hi - lo >= 5:
                vals.append(float(np.median(lift[lo:hi])))
        return float(np.mean(vals)) if vals else 0.0

    def row(self, cid: str, day, is_short: int, duration: float, topics: set,
            followers: float, category: str):
        """Feature dict for a post by `cid` going live on `day`, or None if too little history."""
        h = self.by_creator.get(cid)
        if h is None:
            return None
        day = np.datetime64(day, "D")
        n = int(np.searchsorted(h["date"], day))  # strictly earlier days only
        if n < MIN_HISTORY:
            return None
        lo = max(0, n - RECENT)
        logv, short = h["logv"][lo:n], h["short"][lo:n]
        same_all = h["logv"][:n][h["short"][:n] == is_short][-RECENT:]
        level = float(np.median(same_all if len(same_all) >= MIN_HISTORY else logv))
        span = max(1, int((h["date"][n - 1] - h["date"][lo]) / np.timedelta64(1, "D")))
        topic_posts = [i for i in range(n) if h["topics"][i] & topics]
        lift = 0.0
        if topic_posts:
            vals = h["logv"][topic_posts[-RECENT:]]
            # shrink towards zero when the creator has only a few posts on the topic
            lift = float((np.median(vals) - np.median(logv)) * len(vals) / (len(vals) + 3))
        out = {
            "level": level,
            "spread": float(np.std(logv)),
            "mean_gap": float(np.mean(logv) - level),
            "momentum": float(np.median(h["logv"][max(0, n - 3):n]) - np.median(logv)),
            "n_prior": min(n, 50),
            "n_same_format": len(same_all),
            "days_since": int((day - h["date"][n - 1]) / np.timedelta64(1, "D")),
            "per_week": 7 * len(logv) / span,
            "short_share": float(np.mean(short)),
            "is_short": is_short,
            "log_duration": float(np.log1p(duration)),
            "topic_familiarity": len(topic_posts) / n,
            "topic_lift": lift,
            "topic_trend": self.topic_trend(topics, day),
            "log_followers": float(np.log1p(followers)),
            "category": CATEGORIES.index(category) if category in CATEGORIES else len(CATEGORIES),
        }
        out.update({f"t_{t}": int(t in topics) for t in TOPIC_FEATURES})
        return out


def build_table(posts: pd.DataFrame, creators: pd.DataFrame, history: History) -> pd.DataFrame:
    rows = []
    for p in posts.itertuples():
        c = creators.loc[p.creator]
        f = history.row(p.creator, p.date, p.is_short, p.duration_sec, split(p.topics),
                        c.followers, c.category)
        if f is None:
            continue
        prior = history.by_creator[p.creator]
        n = int(np.searchsorted(prior["date"], np.datetime64(p.date, "D")))
        recent = np.expm1(prior["logv"][max(0, n - RECENT):n])
        f.update(post=p.post, creator=p.creator, date=p.date, views=p.views,
                 eng_rate=(p.likes + p.comments) / p.views,
                 base_mean=float(recent.mean()), base_median=float(np.median(recent)),
                 base_format=float(np.expm1(f["level"])),
                 recent_views=[int(v) for v in recent])
        rows.append(f)
    return pd.DataFrame(rows)
