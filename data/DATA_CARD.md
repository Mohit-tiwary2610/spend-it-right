# Data card

**Source:** https://github.com/bannushaxddd/indian-creator-lab, file `data/analytics.db`, commit `6715b06`.
Collected by that repository's author with the YouTube Data API v3; counts captured 23 August 2026.

**Licence:** the source repository has **no licence file**. The YouTube numbers are public, but check the
YouTube API Services Terms before reusing them, and prefer `scripts/collect_youtube.py` (your own key).

| File | Columns |
|---|---|
| `posts.csv` | post code, creator code, publish date, length, Short flag, topic labels, safety labels, views, likes, comments |
| `creators.csv` | creator code, niche, category, language, followers (rounded to 2 significant figures) |
| `meta.json` | "today" for the planner and the evaluation cutoff |

**Real:** post counts, dates, lengths, follower counts (rounded), views (rounded to 3 figures).
**Simulated:** creator prices, brands, goals, budgets (not stored here).
**Removed:** names, handles, channel and video ids, titles, descriptions, tags.
**Limits:** one snapshot; about 50 latest videos per creator; organic posts only.

Rebuild: clone the source, then `python scripts/prepare_data.py path/to/analytics.db`.
