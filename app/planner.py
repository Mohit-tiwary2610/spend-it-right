"""Turns the three agents' findings into one spending plan, and settles their disagreements."""
import numpy as np
import pandas as pd

from .audit import CampaignAuditor
from .config import (MATURE_DAYS, MAX_CREATORS, MAX_POSTS_PER_CREATOR, MAX_SHARE_PER_CREATOR,
                     REPEAT_DECAY, SEED, TODAY)
from .features import History, build_table
from .model import InfluencerIntel
from .prices import price
from .trends import TrendScout

TRUST = {"clear": 1.0, "check": 0.75, "hold": 0.0}
BUCKETS = 500
DURATION = {1: 45, 0: 600}  # assumed length of the commissioned video, seconds


class Engine:
    """Everything fitted once, as of a given date."""

    def __init__(self, posts, creators, as_of=TODAY, mature_days=MATURE_DAYS):
        as_of = pd.Timestamp(as_of)
        self.as_of, self.creators = as_of, creators
        # only posts that had time to collect views teach the model
        known = posts[posts["date"] <= as_of - pd.Timedelta(days=mature_days)]
        self.history = History(known)
        self.model = InfluencerIntel().fit(build_table(known, creators, self.history))
        self.auditor = CampaignAuditor(known, creators, as_of)
        self.trends = TrendScout(posts, as_of - pd.Timedelta(days=mature_days))
        self._pred = {}

    def predictions(self, topics: tuple) -> pd.DataFrame:
        """One row per (creator, format): what a commissioned post on these topics should do."""
        if topics not in self._pred:
            rows = []
            for cid in self.auditor.stats:
                c, h = self.creators.loc[cid], self.history.by_creator[cid]
                for short in (0, 1):
                    n_fmt = int((h["short"] == short).sum())
                    if n_fmt < 3:
                        continue
                    f = self.history.row(cid, self.as_of, short, DURATION[short], set(topics), c.followers, c.category)
                    if f is None:
                        continue
                    f.update(creator=cid, is_short=short, format_posts=n_fmt)
                    rows.append(f)
            t = pd.DataFrame(rows)
            pred = self.model.predict(t)
            self._pred[topics] = pd.concat([t[["creator", "is_short", "format_posts"]], pred], axis=1)
        return self._pred[topics]


def candidates(engine: Engine, brief: dict) -> pd.DataFrame:
    """Every option with its price, the three agents' opinions and a ranking value."""
    topics = tuple(sorted(brief["topics"]))
    df = engine.predictions(topics).copy()
    trend = engine.trends.multiplier(list(topics))
    rows = []
    for r in df.itertuples():
        c = engine.creators.loc[r.creator]
        fit = engine.auditor.fit(r.creator, brief["topics"], brief["categories"])
        aud = engine.auditor.report(r.creator)
        included = r.creator in brief["include"]
        why_out = ""
        if r.creator in brief["exclude"]:
            why_out = "you removed them"
        elif brief["format"] and (brief["format"] == "short") != bool(r.is_short):
            why_out = f"no {brief['format']}-form history"
        elif not included and not fit["eligible"]:
            why_out = "content does not match this campaign"
        elif not included and c.category in brief["avoid_categories"]:
            why_out = "category you asked to avoid"
        elif not included and any(aud["shares"].get(f, 0) >= 0.10 for f in brief["avoid_flags"]):
            why_out = "content you asked to avoid"
        elif not included and brief["language"] and c.language != brief["language"]:
            why_out = "different language"
        elif not included and brief["max_followers"] and c.followers > brief["max_followers"]:
            why_out = "bigger than the creator size you asked for"
        elif not included and aud["status"] == "hold":
            why_out = "Campaign Auditor put them on hold"
        cost = price(c.followers, r.usual, bool(r.is_short), brief["price_mode"])
        base = r.mid
        if brief["cautious"]:
            base = 0.3 * r.mid + 0.7 * r.low
        if brief["objective"] == "engagement":
            base = base * r.eng_rate
        trust = TRUST[aud["status"]] or 0.5  # an insisted-on "hold" creator is still discounted
        value = base * (0.05 + 0.95 * fit["score"] ** 1.5) * trust * trend
        rows.append({"creator": r.creator, "is_short": int(r.is_short), "price": cost, "low": float(r.low),
                     "mid": float(r.mid), "high": float(r.high), "usual": float(r.usual),
                     "eng_rate": float(r.eng_rate), "format_posts": int(r.format_posts),
                     "followers": int(c.followers), "category": c.category, "fit": fit, "audit": aud,
                     "value": float(value), "why_out": why_out})
    return pd.DataFrame(rows)


def optimise(cands: pd.DataFrame, budget: int, include: list, max_creators: int = MAX_CREATORS) -> list:
    """Exact knapsack: at most one format per creator, 1..3 posts, capped share of budget."""
    pool = cands[cands["why_out"] == ""]
    if pool.empty or budget <= 0:
        return []
    unit = budget / BUCKETS
    groups = {cid: g for cid, g in pool.groupby("creator", sort=True)}
    required = [c for c in include if c in groups]
    order = required + [c for c in groups if c not in required]
    K = max(max_creators, len(required))
    dp = np.full((K + 1, BUCKETS + 1), -np.inf)
    dp[0, :] = 0.0
    trail = []
    for cid in order:
        must = cid in required
        new = np.full_like(dp, -np.inf) if must else dp.copy()
        choice = np.full((K + 1, BUCKETS + 1), -1, dtype=int)
        opts = []
        for r in groups[cid].itertuples():
            limit = 1 if r.audit["status"] != "clear" else MAX_POSTS_PER_CREATOR
            for k in range(1, limit + 1):
                cost = k * r.price
                if cost > budget or (cost > MAX_SHARE_PER_CREATOR * budget and not (must and k == 1)):
                    continue
                units = int(np.ceil(cost / unit - 1e-9))
                opts.append((r.Index, k, units, r.value * sum(REPEAT_DECAY ** i for i in range(k))))
        for j, (_, _, units, value) in enumerate(opts):
            cand = dp[:-1, : BUCKETS + 1 - units] + value
            better = cand > new[1:, units:]
            new[1:, units:][better] = cand[better]
            choice[1:, units:][better] = j
        if must and not opts:
            continue
        dp = new
        trail.append((opts, choice))
    n = int(np.argmax(dp[:, BUCKETS]))
    if not np.isfinite(dp[n, BUCKETS]):
        return []
    picks, b = [], BUCKETS
    for opts, choice in reversed(trail):
        j = choice[n, b]
        if j >= 0:
            row, k, units, _ = opts[j]
            picks.append((row, k))
            n, b = n - 1, b - units
    return sorted(picks, key=lambda p: -cands.loc[p[0], "price"] * p[1])


def simulate_total(cands: pd.DataFrame, picks: list, draws: int = 4000) -> dict:
    """80% range of the plan total. Posts by one creator move together; creators barely do."""
    rng = np.random.default_rng(SEED)
    views, eng = np.zeros(draws), np.zeros(draws)
    market = rng.standard_normal(draws)
    for row, k in picks:
        r = cands.loc[row]
        mine = rng.standard_normal(draws)
        lo, mid, hi = np.log1p([r["low"], r["mid"], r["high"]])
        for _ in range(k):
            z = np.sqrt(0.1) * market + np.sqrt(0.4) * mine + np.sqrt(0.5) * rng.standard_normal(draws)
            v = np.expm1(mid + np.where(z > 0, z * (hi - mid), z * (mid - lo)) / 1.2816)
            v = np.maximum(v, 0)
            views += v
            eng += v * r["eng_rate"]
    q = lambda a: {n: int(round(float(np.quantile(a, p)))) for n, p in (("low", .1), ("mid", .5), ("high", .9))}
    return {"views": q(views), "engagements": q(eng)}


def make_plan(engine: Engine, brief: dict):
    cands = candidates(engine, brief)
    picks = optimise(cands, brief["budget"], brief["include"], brief["max_creators"])
    return cands, picks
