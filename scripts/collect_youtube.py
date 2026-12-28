"""Collect your own, fresher data with a free YouTube Data API v3 key.

    1. console.cloud.google.com -> new project -> enable "YouTube Data API v3" -> create API key
    2. write channels.txt, one creator per line:   @handle,category,language
       categories: beauty fashion lifestyle mens-fashion gadgets coding
    3. $env:YOUTUBE_API_KEY="..."   then   python scripts/collect_youtube.py channels.txt
    4. $env:DATA_DIR="data_mine"; $env:EVAL_DIR="eval_mine"; python scripts/evaluate.py

Results go to data_mine/ (anonymised) so the shipped data/ stays untouched. Raw
numbers per run are appended to data_mine/snapshots.csv (keep it private): after a
week or two of daily runs you can measure views at a fixed age, which is better.
Check the YouTube API Services Terms before storing or publishing data.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_data import FLAGS, TOPICS, labels, sig  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data_mine"
PREFIX = {"beauty": "B", "fashion": "F", "lifestyle": "L", "mens-fashion": "M", "gadgets": "G", "coding": "C"}
PER_CHANNEL = 150


def api(path: str, **params) -> dict:
    params["key"] = os.environ["YOUTUBE_API_KEY"]
    url = f"https://www.googleapis.com/youtube/v3/{path}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def seconds(iso: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", iso or "")
    d, h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0, 0)
    return d * 86400 + h * 3600 + mi * 60 + s


def channel_posts(handle: str):
    found = api("channels", part="contentDetails,statistics", forHandle=handle).get("items")
    if not found:
        print("  not found:", handle)
        return None, []
    uploads = found[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], ""
    while len(ids) < PER_CHANNEL:
        page = api("playlistItems", part="contentDetails", playlistId=uploads, maxResults=50, pageToken=token)
        ids += [i["contentDetails"]["videoId"] for i in page["items"]]
        token = page.get("nextPageToken")
        if not token:
            break
    videos = []
    for i in range(0, len(ids[:PER_CHANNEL]), 50):
        videos += api("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]))["items"]
    return int(found[0]["statistics"].get("subscriberCount", 0)), videos


def main(channel_file: str):
    if "YOUTUBE_API_KEY" not in os.environ:
        sys.exit("Set YOUTUBE_API_KEY first.\n" + __doc__)
    posts, creators, raw, counter = [], [], [], {}
    for row in Path(channel_file).read_text(encoding="utf-8-sig").splitlines():
        if not row.strip() or row.startswith("#"):
            continue
        handle, category, language = [x.strip() for x in row.split(",")]
        if category not in PREFIX:
            sys.exit(f"Unknown category '{category}' for {handle}")
        followers, videos = channel_posts(handle)
        if not videos:
            continue
        counter[category] = counter.get(category, 0) + 1
        code = f"{PREFIX[category]}{counter[category]:02d}"
        creators.append({"creator": code, "niche": "tech" if category in ("gadgets", "coding") else "fashion",
                         "category": category, "language": language, "followers": sig(followers, 2)})
        for v in videos:
            st, sn = v.get("statistics", {}), v["snippet"]
            views, secs = int(st.get("viewCount", 0)), seconds(v["contentDetails"].get("duration"))
            if not views or not secs:
                continue
            short_text = (sn["title"] + " " + " ".join(sn.get("tags", []))).lower()
            posts.append({"creator": code, "date": sn["publishedAt"][:10], "duration_sec": secs,
                          "is_short": int(secs <= 180), "topics": labels(short_text, TOPICS),
                          "flags": labels(short_text + " " + sn.get("description", "")[:400].lower(), FLAGS),
                          "views": sig(views, 3), "likes": int(st.get("likeCount", 0)),
                          "comments": int(st.get("commentCount", 0))})
            raw.append({"captured": str(date.today()), "video_id": v["id"], "views": views})
        print(f"  {code}: {len(videos)} videos")
    if not posts:
        sys.exit("Nothing collected.")
    OUT.mkdir(exist_ok=True)
    p = pd.DataFrame(posts).sort_values(["date", "creator", "views"]).reset_index(drop=True)
    p.insert(0, "post", [f"P{i:05d}" for i in range(len(p))])
    p.to_csv(OUT / "posts.csv", index=False)
    pd.DataFrame(creators).to_csv(OUT / "creators.csv", index=False)
    snap = OUT / "snapshots.csv"
    pd.DataFrame(raw).to_csv(snap, mode="a", header=not snap.exists(), index=False)
    (OUT / "meta.json").write_text(json.dumps({
        "as_of": str(date.today()), "test_cutoff": str(date.today() - timedelta(days=50)),
        "source": "YouTube Data API v3, collected with collect_youtube.py"}, indent=1))
    print(f"{len(p)} posts from {len(creators)} creators -> {OUT}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
