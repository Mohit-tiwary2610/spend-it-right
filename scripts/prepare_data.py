"""Turn the public source database into the anonymised tables this project uses.

Source : https://github.com/bannushaxddd/indian-creator-lab  (data/analytics.db,
         commit 6715b06, YouTube Data API v3 snapshot taken 2026-08-23)

Usage  : git clone https://github.com/bannushaxddd/indian-creator-lab ../source
         python scripts/prepare_data.py ../source/data/analytics.db

Creator names, handles, channel ids, video ids, titles, descriptions and tags are
NOT written out. Text is reduced to labels from the fixed vocabulary below.
"""
import math
import re
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "data"
SNAPSHOT_DATE = "2026-08-23"
SEED = 7

TOPICS = {
    "skincare": r"skin ?care|sun ?screen|\bspf\b|moisturi|serum|acne|pimple|face ?wash|cleanser|glow|tan removal|pigmentation|dermat",
    "makeup": r"make ?up|lipstick|foundation|concealer|kajal|eyeliner|mascara|blush|\bgrwm\b|nykaa|beauty",
    "haircare": r"\bhair\b|hair ?care|shampoo|conditioner|hair ?style|hairfall",
    "fashion": r"fashion|outfit|styling|\bootd\b|haul|saree|kurta|\bdress|jeans|sneaker|shoes|wardrobe|lookbook|myntra|ajio|jewel",
    "grooming": r"groom|beard|perfume|fragrance|deodorant|men'?s? (style|fashion)|hairstyle for men",
    "fitness": r"fitness|workout|\bgym\b|weight ?loss|protein|yoga|diet\b",
    "food": r"\bfood\b|recipe|cooking|restaurant|street food|\beat(ing)?\b",
    "travel": r"travel|\btrip\b|vacation|\bgoa\b|dubai|manali|itinerary|airport",
    "lifestyle": r"vlog|day in (my|the) life|routine|lifestyle|room tour|shopping|unbox(ing)? (my )?gift",
    "student": r"college|student|campus|hostel|\bexam|\bfresher|placement|\bschool\b|\bjee\b|b\.?tech|semester",
    "phones": r"smartphone|\bphone|iphone|\b5g\b|oneplus|redmi|realme|samsung|\bvivo\b|\boppo\b|pixel|android|\bios\b",
    "laptops": r"laptop|macbook|\bpc\b|monitor|keyboard|processor|\bgpu\b",
    "gadgets": r"gadget|earbuds|headphone|smart ?watch|speaker|camera|\btv\b|unboxing|tech news",
    "gaming": r"\bgaming\b|\bgame\b|bgmi|free fire|valorant|playstation|xbox",
    "coding": r"coding|\bcoder\b|\bcode (in|with)\b|(?<!mind )(?<!subconscious )\bprogramming|python|\bjava\b|javascript|\bdsa\b|leetcode|developer|web ?dev|\bsql\b|github",
    "ai": r"\bai\b|artificial intelligence|chatgpt|gemini|claude|\bllm|machine learning|\bagent(s|ic)?\b",
    "career": r"career|\bjob|(job|coding|mock|technical|hr) interview|interview (question|prep|experience|tip|crack|round)|resume|salary|internship|hiring|roadmap|\bcourses?\b(?<!of course)",
    "finance": r"money|invest|stock|mutual fund|credit card|\bloan\b|\bupi\b",
}
FLAGS = {
    "gambling": r"\bbetting\b|casino|rummy|teen patti|dream ?11|satta|gambl",
    "alcohol_tobacco": r"\bbeer\b|whisk(e)?y|\bvodka\b|\bvape\b|cigarette|hookah",
    "controversy": r"\bexpos(e|ed|ing)\b|controvers|\broast(ed|ing)?\b|\bdrama\b|\bfraud\b",
    "politics": r"election|\bbjp\b|congress party|politic|parliament",
    "crypto": r"crypto|bitcoin|\bnft\b",
    "giveaway": r"give ?away|free iphone",
    "sponsored": r"#ad\b|sponsored|paid partnership|#collab\b|in collaboration with",
}
CODE = {"beauty": "B", "fashion": "F", "lifestyle": "L", "mens-fashion": "M", "mens-lifestyle": "M",
        "gadgets": "G", "coding": "C"}


def labels(text: str, vocab: dict) -> str:
    return "|".join(k for k, pat in vocab.items() if re.search(pat, text))


def sig(x: float, n: int) -> int:
    if not x or x <= 0:
        return 0
    return int(round(x, -int(math.floor(math.log10(x))) + n - 1))


def main(db_path: str) -> None:
    con = sqlite3.connect(f"file:{Path(db_path).resolve()}?mode=ro", uri=True)
    v = pd.read_sql(
        "select v.video_id, v.creator_id, v.title, v.description, v.tags, v.published_at, v.duration_sec, "
        "v.is_short, c.niche, c.sub_niche, c.language, c.subscriber_count "
        "from videos v join creators c on c.id = v.creator_id where v.source = 'watchlist'", con)
    s = pd.read_sql("select video_id, captured_at, view_count, like_count, comment_count from snapshots", con)
    s = s.sort_values("captured_at").drop_duplicates("video_id", keep="last")
    v = v.merge(s, on="video_id", how="inner")
    v = v[(v.view_count > 0) & (v.duration_sec > 0)].copy()

    ids = sorted(v.creator_id.unique())
    np.random.default_rng(SEED).shuffle(ids)
    meta = v.drop_duplicates("creator_id").set_index("creator_id")
    counter, anon = {}, {}
    for cid in ids:
        letter = CODE.get(meta.loc[cid, "sub_niche"], "T")
        counter[letter] = counter.get(letter, 0) + 1
        anon[cid] = f"{letter}{counter[letter]:02d}"

    text = (v.title.fillna("") + " " + v.tags.fillna("").str.replace("|", " ") + " "
            + v.description.fillna("").str[:400]).str.lower()
    title_tags = (v.title.fillna("") + " " + v.tags.fillna("").str.replace("|", " ")).str.lower()
    posts = pd.DataFrame({
        "creator": v.creator_id.map(anon),
        "date": pd.to_datetime(v.published_at, utc=True, format="mixed").dt.strftime("%Y-%m-%d"),
        "duration_sec": v.duration_sec.astype(int),
        "is_short": v.is_short.astype(int),
        "topics": [labels(t, TOPICS) for t in title_tags],
        "flags": [labels(t, FLAGS) for t in text],
        "views": [sig(x, 3) for x in v.view_count],
        "likes": v.like_count.fillna(0).astype(int),
        "comments": v.comment_count.fillna(0).astype(int),
    }).sort_values(["date", "creator", "views"]).reset_index(drop=True)
    posts.insert(0, "post", [f"P{i:05d}" for i in range(len(posts))])

    creators = pd.DataFrame([{
        "creator": anon[cid], "niche": meta.loc[cid, "niche"], "category": meta.loc[cid, "sub_niche"],
        "language": meta.loc[cid, "language"], "followers": sig(meta.loc[cid, "subscriber_count"], 2),
    } for cid in ids]).sort_values("creator")

    OUT.mkdir(exist_ok=True)
    posts.to_csv(OUT / "posts.csv", index=False)
    creators.to_csv(OUT / "creators.csv", index=False)
    print(f"{len(posts)} posts, {len(creators)} creators -> {OUT}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
