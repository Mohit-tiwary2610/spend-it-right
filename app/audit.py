"""Campaign Auditor: can the numbers be trusted, and does the creator suit the brand?

A flag is something to check, never an accusation.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from .config import SEED
from .data import split

FLAG_LABEL = {"gambling": "betting or gambling", "alcohol_tobacco": "alcohol or tobacco",
              "controversy": "call-outs or controversy", "politics": "politics", "crypto": "crypto",
              "giveaway": "giveaways", "sponsored": "paid posts"}


class CampaignAuditor:
    def __init__(self, posts: pd.DataFrame, creators: pd.DataFrame, as_of):
        posts = posts[posts["date"] < pd.Timestamp(as_of)]
        rows = {}
        for cid, g in posts.groupby("creator"):
            g = g.tail(50)
            views = g["views"].astype(float)
            rows[cid] = {
                "n": len(g),
                "eng": float(np.median((g["likes"] + g["comments"]) / views)),
                "talk": float(np.median(g["comments"] / np.maximum(g["likes"], 1))),
                "spike": float(views.max() / max(views.median(), 1)),
                "reach": float(views.median() / max(creators.loc[cid, "followers"], 1)),
                "category": creators.loc[cid, "category"],
                "topics": [split(t) for t in g["topics"]],
                "flags": [split(f) for f in g["flags"]],
            }
        self.stats = rows
        f = pd.DataFrame.from_dict(rows, orient="index")
        X = np.log(f[["eng", "talk", "spike", "reach"]].astype(float) + 1e-5)
        forest = IsolationForest(n_estimators=300, contamination=0.1, random_state=SEED).fit(X)
        self.unusual = dict(zip(f.index, forest.predict(X) == -1))
        self.q = {c: f[c].quantile([0.03, 0.97]).values for c in ["eng", "talk", "spike", "reach"]}

    def report(self, cid: str) -> dict:
        s, q, notes = self.stats[cid], self.q, []
        if s["eng"] < q["eng"][0]:
            notes.append(f"Very few likes or comments per view ({s['eng']:.2%}), so views may not mean attention")
        if s["eng"] > q["eng"][1]:
            notes.append(f"Unusually high likes and comments per view ({s['eng']:.1%})")
        if s["talk"] > q["talk"][1]:
            notes.append(f"Unusually many comments per like ({s['talk']:.2f})")
        if s["spike"] > q["spike"][1]:
            notes.append(f"One post has {s['spike']:.0f}x their typical views, which inflates any average")
        if s["reach"] < q["reach"][0]:
            notes.append(f"A typical post reaches only {s['reach']:.2%} of followers")
        if self.unusual[cid] and notes:
            notes.append("The overall pattern is unlike most creators here (isolation forest)")
        shares = {k: np.mean([k in f for f in s["flags"]]) for k in FLAG_LABEL}
        content = [f"{shares[k]:.0%} of recent posts mention {FLAG_LABEL[k]}"
                   for k in ("gambling", "alcohol_tobacco", "controversy", "politics", "crypto") if shares[k] >= 0.10]
        severe = shares["gambling"] >= 0.10 or shares["controversy"] >= 0.25 or len(notes) >= 3
        status = "hold" if severe else "check" if (notes or content or s["n"] < 8) else "clear"
        if s["n"] < 8:
            notes.append(f"Only {s['n']} posts on record, too few to judge")
        return {"status": status, "notes": notes + content, "engagement_rate": round(s["eng"], 4),
                "posts_on_record": s["n"], "shares": {k: round(float(v), 3) for k, v in shares.items()}}

    def fit(self, cid: str, topics: list, categories: list) -> dict:
        """How well the creator suits this campaign, 0..1, from their own post labels."""
        s = self.stats[cid]
        # "student" describes the audience, not the product: a coding channel full of
        # student posts is still the wrong place for a sunscreen
        wanted = set(topics) - {"student"} or set(topics)
        share = float(np.mean([bool(t & wanted) for t in s["topics"]])) if wanted else 0.0
        count = int(sum(bool(t & wanted) for t in s["topics"]))
        cat = s["category"] in categories
        # the first category listed is the core one for this product, the rest are neighbours
        cat_score = 0.0 if not cat else 0.5 if s["category"] == categories[0] else 0.25
        score = float(np.clip(cat_score + 0.5 * min(1.0, share / 0.3), 0.0, 1.0))
        # from outside the category, require posts on the product itself (the first topic), not a related one
        core = [t for t in topics if t in wanted][:1]
        core_share = float(np.mean([bool(t & set(core)) for t in s["topics"]])) if core else 0.0
        return {"score": round(score, 3), "topic_share": round(share, 3), "topic_posts": count,
                "category_match": cat, "eligible": bool(cat or core_share >= 0.15)}
