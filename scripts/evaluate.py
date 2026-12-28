"""The brief's four checks. Writes eval/results.json.   python scripts/evaluate.py"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import (EVAL_DIR, MATURE_DAYS, MAX_SHARE_PER_CREATOR, SEED, TEST_CUTOFF,  # noqa: E402
                        TODAY)
from app.data import load_creators, load_posts  # noqa: E402
from app.features import FEATURES, History, build_table  # noqa: E402
from app.llm_prompt import line, sample  # noqa: E402
from app.model import InfluencerIntel  # noqa: E402
from app.planner import Engine, make_plan, optimise, simulate_total  # noqa: E402
from app.trends import backtest  # noqa: E402

TEST_BRIEFS = {
    "sunscreen": (["skincare"], ["beauty", "lifestyle"]),
    "makeup": (["makeup"], ["beauty", "lifestyle", "fashion"]),
    "clothing": (["fashion"], ["fashion", "mens-fashion", "lifestyle"]),
    "phone": (["phones"], ["gadgets"]),
    "earbuds": (["gadgets"], ["gadgets"]),
    "coding course": (["coding", "career"], ["coding"]),
    "AI tool": (["ai"], ["coding", "gadgets"]),
    "student laptop": (["laptops", "student"], ["gadgets", "coding"]),
}
BUDGETS = [600_000, 1_000_000]


def log_err(pred, actual):
    return np.abs(np.log1p(pred) - np.log1p(actual))


def score(pred, actual):
    e = log_err(pred, actual)
    return {"median_log_error": round(float(np.median(e)), 3), "mean_log_error": round(float(e.mean()), 3),
            "typical_factor": round(float(np.exp(np.median(e))), 2), "n": int(len(e))}


def paired_ci(model_pred, other_pred, actual, creators, draws=2000):
    """Mean log-error reduction, with a 95% interval from resampling whole creators."""
    d = log_err(other_pred, actual) - log_err(model_pred, actual)
    rng = np.random.default_rng(SEED)
    ids = np.unique(creators)
    where = {i: np.where(creators == i)[0] for i in ids}
    boots = [d[np.concatenate([where[i] for i in rng.choice(ids, len(ids))])].mean() for _ in range(draws)]
    return {"reduction": round(float(d.mean()), 4),
            "ci95": [round(float(v), 4) for v in np.percentile(boots, [2.5, 97.5])]}


def forecast_checks(posts, creators):
    known = posts[posts["date"] <= pd.Timestamp(TODAY) - pd.Timedelta(days=MATURE_DAYS)]
    table = build_table(known, creators, History(known))
    train = table[table["date"] < pd.Timestamp(TEST_CUTOFF)]
    test = table[table["date"] >= pd.Timestamp(TEST_CUTOFF)]
    model = InfluencerIntel().fit(train)
    pred = model.predict(test)
    y, who = test["views"].values, test["creator"].values

    out = {"split": {"cutoff": str(TEST_CUTOFF), "train_posts": len(train), "test_posts": len(test),
                     "test_creators": int(test["creator"].nunique())}}
    out["errors"] = {"trained model": score(pred["mid"].values, y)}
    out["model_vs"] = {}
    for name, col in [("creator's recent average", "base_mean"), ("creator's recent median", "base_median"),
                      ("recent median, same format", "base_format")]:
        out["errors"][name] = score(test[col].values, y)
        out["model_vs"][name] = paired_ci(pred["mid"].values, test[col].values, y, who)
        lift_true = np.log1p(y) - np.log1p(test[col].values)
        lift_pred = np.log1p(pred["mid"].values) - np.log1p(test[col].values)
        out["model_vs"][name]["rank_corr_of_lift"] = round(float(spearmanr(lift_pred, lift_true).statistic), 3)

    # language-model baseline, on the fixed random sample it was asked about
    path, asked = EVAL_DIR / "llm_baseline_guesses.csv", EVAL_DIR / "llm_baseline_questions.txt"
    if path.exists() and asked.exists():
        s = sample(test, 200)
        g = pd.read_csv(path).set_index("id")["guess"]
        s = s[s["qid"].isin(g.index)]
        # guesses only count if the model was shown the same view histories (field 7)
        shown = {t.split(" | ")[0]: t.split(" | ")[6] for t in asked.read_text().splitlines() if t.startswith("q")}
        s = s[[shown.get(r.qid) == line(r).split(" | ")[6] for _, r in s.iterrows()]]
    else:
        s = test.iloc[:0]
    if len(s) >= 50:
        guess = g.loc[s["qid"]].values.astype(float)
        p, actual = pred.loc[s.index, "mid"].values, s["views"].values
        out["llm_sample"] = {
            "n": len(s),
            "language model guess": score(guess, actual),
            "trained model": score(p, actual),
            "creator's recent average": score(s["base_mean"].values, actual),
            "recent median, same format": score(s["base_format"].values, actual),
            "model_vs_llm": paired_ci(p, guess, actual, s["creator"].values),
        }

    inside = (y >= pred["low"].values) & (y <= pred["high"].values)
    out["calibration"] = {
        "target": 0.8, "overall": round(float(inside.mean()), 3),
        "short": round(float(inside[test["is_short"].values == 1].mean()), 3),
        "long": round(float(inside[test["is_short"].values == 0].mean()), 3),
        "below_range": round(float((y < pred["low"].values).mean()), 3),
        "above_range": round(float((y > pred["high"].values).mean()), 3),
        "median_high_over_low": round(float(np.median(pred["high"] / np.maximum(pred["low"], 1))), 1),
        "by_category": {k: {"coverage": round(float(inside[g].mean()), 3), "n": int(len(g))}
                        for k, g in pd.Series(np.arange(len(test))).groupby(
                            creators.loc[who, "category"].values) if len(g) >= 40},
    }
    out["errors_by_format"] = {
        n: {"trained model": score(pred["mid"].values[m], y[m]),
            "recent median, same format": score(test["base_format"].values[m], y[m])}
        for n, m in [("short", test["is_short"].values == 1), ("long", test["is_short"].values == 0)]}

    no_f = InfluencerIntel([f for f in FEATURES if f != "log_followers"]).fit(train).predict(test)
    out["without_follower_count"] = score(no_f["mid"].values, y)
    out["engagement_rate_mae"] = {
        "model": round(float(np.median(np.abs(pred["eng_rate"] - test["eng_rate"]))), 4),
        "global median": round(float(np.median(np.abs(train["eng_rate"].median() - test["eng_rate"]))), 4)}
    return out


def plan_check(posts, creators, price_mode, score="mean"):
    """Plan with data before the cutoff, then score both strategies on the posts that came after."""
    cutoff = pd.Timestamp(TEST_CUTOFF)
    engine = Engine(posts[posts["date"] < cutoff], creators, as_of=TEST_CUTOFF, mature_days=0)
    later = posts[(posts["date"] >= cutoff) & (posts["date"] <= pd.Timestamp(TODAY) - pd.Timedelta(days=MATURE_DAYS))]
    real = later.groupby(["creator", "is_short"])["views"].agg(score).to_dict()  # one later figure per creator
    rows = []
    for name, (topics, cats) in TEST_BRIEFS.items():
        for budget in BUDGETS:
            brief = dict(topics=topics, categories=cats, budget=budget, include=[], exclude=[], format=None,
                         avoid_categories=[], avoid_flags=["gambling", "alcohol_tobacco"], language=None,
                         max_followers=None, cautious=False, objective="views", max_creators=8,
                         price_mode=price_mode)
            cands, _ = make_plan(engine, brief)
            # both strategies may only buy creators who did post again (so results can be observed)
            seen = np.array([(r.creator, r.is_short) in real for r in cands.itertuples()])
            cands.loc[~seen, "why_out"] = "no later post to score"
            picks = optimise(cands, budget, [], 8)
            pool = cands[cands["why_out"] == ""]
            if not picks or pool.empty:
                continue
            most = most_followed(pool, budget)
            result = lambda ps: float(sum(real[(cands.loc[i, "creator"], cands.loc[i, "is_short"])] * k for i, k in ps))
            spend = lambda ps: int(sum(cands.loc[i, "price"] * k for i, k in ps))
            total = simulate_total(cands, picks)["views"]
            ours, theirs = result(picks), result(most)
            rows.append({"brief": name, "budget": budget, "eligible_creators": int(pool["creator"].nunique()),
                         "our_views": int(ours), "most_followed_views": int(theirs),
                         "our_spend": spend(picks), "most_followed_spend": spend(most),
                         "ratio": round(ours / max(theirs, 1), 2), "predicted_low": total["low"],
                         "predicted_mid": total["mid"], "predicted_high": total["high"],
                         "inside_predicted_range": bool(total["low"] <= ours <= total["high"])})
    ratios = np.array([r["ratio"] for r in rows])
    return {"rows": rows, "median_ratio": round(float(np.median(ratios)), 2),
            "wins": int((ratios > 1.02).sum()), "ties": int((np.abs(ratios - 1) <= 0.02).sum()),
            "losses": int((ratios < 0.98).sum()),
            "inside_range": int(sum(r["inside_predicted_range"] for r in rows)), "n": len(rows)}


def most_followed(pool, budget):
    """Buy the biggest audiences first, one post each, then repeat rounds while money remains."""
    main = pool.sort_values("format_posts", ascending=False).drop_duplicates("creator")
    main = main.sort_values("followers", ascending=False)
    bought, left = {}, budget
    for _ in range(3):
        for r in main.itertuples():
            if r.price <= left and (r.Index in bought or len(bought) < 8):
                if (bought.get(r.Index, 0) + 1) * r.price > MAX_SHARE_PER_CREATOR * budget:  # same cap as ours
                    continue
                bought[r.Index] = bought.get(r.Index, 0) + 1
                left -= r.price
    return list(bought.items())


def main():
    posts, creators = load_posts(), load_creators()
    out = forecast_checks(posts, creators)
    out["plan_test"] = {m: plan_check(posts, creators, m) for m in ("blend", "followers", "views")}
    # robustness: one viral post can lift a creator's average, so also score on the median later post
    out["plan_test_median_scoring"] = plan_check(posts, creators, "blend", score="median")
    topics = ["phones", "gadgets", "ai", "coding", "career", "fashion", "makeup", "lifestyle", "student"]
    out["trend_backtest"] = backtest(posts, topics, pd.Timestamp(TODAY) - pd.Timedelta(days=MATURE_DAYS))
    EVAL_DIR.mkdir(exist_ok=True)
    (EVAL_DIR / "results.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if not k.startswith("plan_test")}, indent=1))
    for m, r in out["plan_test"].items():
        print(f"\nprices={m}: median ratio {r['median_ratio']}, wins {r['wins']} ties {r['ties']} "
              f"losses {r['losses']}, actual inside predicted range {r['inside_range']}/{r['n']}")
        for row in r["rows"]:
            print("  ", row["brief"], row["budget"], row["eligible_creators"], row["our_views"],
                  row["most_followed_views"], row["ratio"], row["inside_predicted_range"])


if __name__ == "__main__":
    main()
