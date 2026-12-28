"""The exact information a language model gets for baseline 2: the same facts the model sees."""
import numpy as np
import pandas as pd

from .config import SEED

INSTRUCTIONS = """You are estimating how many views a YouTube post will get (measured a few weeks after posting).
Each line describes one upcoming post using only information known before it went live.
Fields: id | format | length_seconds | topics | creator followers | days since creator's last post |
creator's last 10 posts' views (oldest first) | median views of their recent posts in this same format.
For every id, give your single best guess of the view count as an integer.
Answer with CSV only: id,guess"""


def sample(test: pd.DataFrame, n: int = 200) -> pd.DataFrame:
    out = test.sample(min(n, len(test)), random_state=SEED).copy()
    out["qid"] = [f"q{i:03d}" for i in range(len(out))]
    return out


def line(r) -> str:
    topics = ",".join(k[2:] for k in r.index if k.startswith("t_") and r[k]) or "none"
    return (f"{r.qid} | {'short' if r.is_short else 'long'} | {int(round(np.expm1(r.log_duration)))} | {topics} | "
            f"{int(round(np.expm1(r.log_followers)))} | {r.days_since} | {' '.join(map(str, r.recent_views))} | "
            f"{int(r.base_format)}")
