import pandas as pd

from .config import DATA_DIR


def load_posts() -> pd.DataFrame:
    p = pd.read_csv(DATA_DIR / "posts.csv", parse_dates=["date"], keep_default_na=False)
    return p.sort_values(["date", "post"]).reset_index(drop=True)


# the source has many small tech labels; fold them into the two groups a brand would recognise
BROADER = {"courses": "coding", "data-science": "coding", "dsa": "coding", "cs-theory": "coding",
           "tutorials": "coding", "cybersecurity": "coding", "ai-startups": "coding", "news": "gadgets"}


def load_creators() -> pd.DataFrame:
    c = pd.read_csv(DATA_DIR / "creators.csv").set_index("creator")
    c["category"] = c["category"].replace(BROADER)
    return c


def split(labels: str) -> set:
    return set(labels.split("|")) if labels else set()
