"""SIMULATED creator prices. No real rate card was used; say so wherever a price is shown."""
import math

MODES = ("blend", "followers", "views")


def price(followers: float, usual_views: float, is_short: bool, mode: str = "blend") -> int:
    by_followers = 1.2 * max(followers, 1) ** 0.85  # market habit: pay for audience size
    by_views = 0.6 * max(usual_views, 1)            # Rs 600 per 1,000 usual views
    base = {"blend": math.sqrt(by_followers * by_views), "followers": by_followers, "views": by_views}[mode]
    if is_short:
        base *= 0.6
    return int(max(5000, round(base / 500) * 500))
