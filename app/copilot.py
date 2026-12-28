"""The colleague the manager talks to. Stateless: the brief travels with each request."""
import numpy as np

from . import llm
from .config import DEFAULT_BUDGET, MAX_CREATORS, MIN_CREATORS
from .planner import Engine, candidates, optimise, simulate_total
from .understand import parse, parse_with_llm

CATEGORY_NAME = {"beauty": "beauty", "fashion": "fashion", "lifestyle": "lifestyle", "mens-fashion": "men's fashion",
                 "mens-lifestyle": "men's lifestyle", "gadgets": "gadgets", "coding": "coding"}
MIN_BUDGET, MAX_BUDGET = 10_000, 100_000_000


def new_brief() -> dict:
    return {"goal": "", "product": None, "topics": [], "categories": [], "budget": DEFAULT_BUDGET,
            "budget_stated": False, "include": [], "exclude": [], "format": None, "avoid_categories": [],
            "avoid_flags": ["gambling", "alcohol_tobacco"], "language": None, "max_followers": None,
            "cautious": False, "objective": "views", "max_creators": MAX_CREATORS, "price_mode": "blend",
            "audience": None, "asked": [], "approved": False}


def inr(x: float) -> str:
    s = str(int(round(x)))
    head, tail = (s[:-3], s[-3:]) if len(s) > 3 else ("", s)
    while len(head) > 2:
        tail, head = head[-2:] + "," + tail, head[:-2]
    return "₹" + (f"{head},{tail}" if head else tail)


def short_num(x: float) -> str:
    if x >= 1e7:
        return f"{x / 1e7:.1f} crore"
    if x >= 1e5:
        return f"{x / 1e5:.1f} lakh"
    if x >= 1e3:
        return f"{x / 1e3:.0f}k"
    return f"{x:.0f}"


def apply_patch(brief: dict, patch: dict) -> list:
    changed = []
    for key, value in patch.items():
        if key == "exclude_add":
            brief["exclude"] = sorted(set(brief["exclude"]) | set(value))
            brief["include"] = [c for c in brief["include"] if c not in value]
        elif key == "include_add":
            brief["include"] = sorted(set(brief["include"]) | set(value))
            brief["exclude"] = [c for c in brief["exclude"] if c not in value]
        elif key.endswith("_add"):
            name = key[:-4]
            brief[name] = sorted(set(brief[name]) | set(value))
        elif key == "max_creators_delta":
            brief["max_creators"] = int(np.clip(brief["max_creators"] + value, MIN_CREATORS, 12))
        elif key == "budget":
            brief["budget"] = int(np.clip(value, MIN_BUDGET, MAX_BUDGET))
            brief["budget_stated"] = True
        else:
            brief[key] = value
        changed.append(key)
    return changed


def reasons(engine: Engine, c, brief: dict) -> dict:
    """Plain-language reasons and doubts for one option, all computed from data."""
    h = engine.history.by_creator[c.creator]
    fmt = "Shorts" if c.is_short else "long videos"
    why, doubts = [], []
    why.append(f"About {short_num(c.mid)} views a post (their recent {fmt} usually get {short_num(c.usual)}) "
               f"for {inr(c.price)}")
    topics = set(brief["topics"])
    on = [i for i, t in enumerate(h["topics"]) if t & topics]
    same = [i for i in on if h["short"][i] == c.is_short]  # compare like with like
    if len(same) >= 3:
        lift = float(np.expm1(np.median(h["logv"][same]) - np.median(h["logv"][h["short"] == c.is_short])))
        word = "above" if lift > 0.1 else "below" if lift < -0.1 else "level with"
        size = f"{abs(lift):.0%} " if word != "level with" else ""
        phrase = f"about {1 + lift:.0f} times" if lift >= 1 else f"{size}{word}"  # "1988% above" reads like a glitch
        why.append(f"{len(same)} earlier {fmt} on this subject, doing {phrase} their typical one")
    elif c.fit["topic_posts"]:
        one = "Short" if c.is_short else "long video"
        doubts.append(f"Only {len(same)} earlier {one if len(same) == 1 else fmt} on this subject")
    if c.followers < 1_000_000 and c.usual > 0.15 * c.followers:
        why.append("Rising: views are high for their audience size")
    cost_per_k = 1000 * c.price / max(c.mid, 1)
    why.append(f"About {inr(cost_per_k)} per 1,000 expected views (price is simulated)")
    if c.format_posts < 8:
        doubts.append(f"Only {c.format_posts} {fmt} on record, so I am less sure")
    if c.high / max(c.low, 1) > 8:
        doubts.append("Their views swing widely from post to post")
    if c.fit["topic_posts"] == 0:
        doubts.append("No posts on this subject yet: chosen for who watches them, so test before spending more")
    return {"why": why, "doubts": doubts + list(c.audit["notes"])}


def pick_view(engine, cands, row, k, brief) -> dict:
    c = cands.loc[row]
    condition = None
    if c.audit["status"] != "clear":
        condition = "Pay for one post only, after checking their audience analytics"
    return {"creator": c.creator, "format": "Short" if c.is_short else "Long video", "posts": int(k),
            "price": int(c.price), "spend": int(c.price * k), "category": CATEGORY_NAME.get(c.category, c.category),
            "followers": int(c.followers), "low": int(c.low), "mid": int(c.mid), "high": int(c.high),
            "usual": int(c.usual), "status": c.audit["status"], "condition": condition, **reasons(engine, c, brief)}


def disagreements(engine, cands, picks, brief) -> list:
    """Where the three agents pull in different directions, and what was done about it."""
    trend = [engine.trends.topic(t) for t in brief["topics"]]
    growing = [t["topic"] for t in trend if t["direction"] == "growing"]
    out, chosen = [], {cands.loc[r, "creator"]: k for r, k in picks}
    top = cands[cands["why_out"].isin(["", "Campaign Auditor put them on hold"])].copy()
    top["views_per_rupee"] = top["mid"] / top["price"]
    top = top.sort_values("views_per_rupee", ascending=False).drop_duplicates("creator")
    shortlist = list(chosen) + [c for c in top["creator"].head(6) if c not in chosen]
    for cid in shortlist:
        r = top[top["creator"] == cid]
        if r.empty or r.iloc[0].audit["status"] == "clear":
            continue
        r = r.iloc[0]
        case_for = f"Influencer Intel expects {short_num(r.mid)} views at {inr(r.price)}"
        if growing:
            case_for += f"; Trend Scout sees {', '.join(growing)} growing"
        if cid in chosen:
            ruling = "Kept, but limited to one post, ranked 25% lower, and payment should wait for a check"
        elif r.audit["status"] == "hold":
            ruling = "Held back until you have looked at this and accepted it. You can still add them"
        else:
            ruling = "Left out: after the trust discount, others give more for the money"
        out.append({"creator": cid, "for": case_for, "against": r.audit["notes"][0] if r.audit["notes"] else "",
                    "ruling": ruling})
        if len(out) == 3:
            break
    return out


def given_up(cands, picks, brief) -> list:
    chosen = {cands.loc[r, "creator"] for r, _ in picks}
    pool = cands[(cands["why_out"] == "") & ~cands["creator"].isin(chosen)]
    if pool.empty:
        return []
    out = []
    bar = min((cands.loc[r, "value"] / cands.loc[r, "price"] for r, _ in picks), default=0)
    for r in pool.sort_values("value", ascending=False).drop_duplicates("creator").head(4).itertuples():
        if r.price > 0.35 * brief["budget"]:
            reason = "one post would take more than 35% of the budget"
        elif r.audit["status"] != "clear":
            reason = "Campaign Auditor wants their numbers checked"
        elif r.fit["score"] < 0.4:
            reason = "weak match with your subject"
        elif r.value / r.price < bar:
            reason = "less value per rupee than those chosen"
        else:
            reason = "no room left in the budget or creator limit"
        out.append({"creator": r.creator, "expected": int(r.mid), "price": int(r.price), "reason": reason})
    return out


def what_could_go_wrong(engine, cands, picks, brief) -> list:
    """Re-solve with each main pick performing at its low estimate, to see if the plan survives."""
    out = []
    for row, _ in picks[:3]:
        c = cands.loc[row]
        worse = cands.copy()
        mine = worse["creator"] == c.creator
        worse.loc[mine, "value"] *= worse.loc[mine, "low"] / worse.loc[mine, "mid"].clip(lower=1)
        alt = {worse.loc[r, "creator"] for r, _ in optimise(worse, brief["budget"], brief["include"], brief["max_creators"])}
        trigger = f"If {c.creator}'s first post gets under {short_num(c.low)} views (a 1 in 10 chance)"
        if c.creator in alt:
            out.append(f"{trigger}, pause and review. Even at that level, I would still keep them in the plan.")
        else:
            new = sorted(alt - {cands.loc[r, "creator"] for r, _ in picks})
            then = f"move the money to {', '.join(new[:2])}" if new else "drop them"
            out.append(f"{trigger}, stop paying them and {then}.")
    for t in brief["topics"][:2]:
        info = engine.trends.topic(t)
        if info["direction"] == "growing":
            out.append(f"The {t} trend may already have peaked by the time posts go live.")
    out.append("These are organic posts. A sponsored post often does worse, which would lower every figure.")
    return out


def picks_of(plan: dict) -> list:
    return plan["picks"]


def build_plan(engine: Engine, brief: dict) -> dict:
    cands = candidates(engine, brief)
    picks = optimise(cands, brief["budget"], brief["include"], brief["max_creators"])
    total = simulate_total(cands, picks) if picks else None
    return {"cands": cands, "picks": picks, "view": {
        "budget": brief["budget"], "spend": int(sum(cands.loc[r, "price"] * k for r, k in picks)),
        "posts": int(sum(k for _, k in picks)), "total": total,
        "picks": [pick_view(engine, cands, r, k, brief) for r, k in picks],
        "disagreements": disagreements(engine, cands, picks, brief),
        "given_up": given_up(cands, picks, brief),
        "risks": what_could_go_wrong(engine, cands, picks, brief) if picks else [],
        "trends": [{k: v for k, v in engine.trends.topic(t).items() if k != "series"} for t in brief["topics"]],
        "objective": brief["objective"], "cautious": brief["cautious"],
    }}


def diff(old: dict | None, new: dict) -> dict | None:
    if not old:
        return None
    before = {p["creator"]: p for p in old.get("picks", [])}
    after = {p["creator"]: p for p in new["picks"]}
    return {"added": sorted(set(after) - set(before)), "removed": sorted(set(before) - set(after)),
            "changed": sorted(c for c in set(after) & set(before) if after[c]["spend"] != before[c]["spend"]),
            "views_before": (old.get("total") or {}).get("views", {}).get("mid"),
            "views_after": (new["total"] or {}).get("views", {}).get("mid")}


def summary(plan: dict, brief: dict) -> str:
    v = plan["view"]
    t = v["total"]
    goal = f"{brief['product']}" + (f" aimed at {brief['audience']}" if brief["audience"] else "")
    lead = v["picks"][0]
    text = (f"For {goal}, I would spend {inr(v['spend'])} of {inr(v['budget'])} on {len(v['picks'])} creators "
            f"({v['posts']} posts). Expect about {short_num(t['views']['mid'])} views and "
            f"{short_num(t['engagements']['mid'])} likes and comments. 80% range: "
            f"{short_num(t['views']['low'])} to {short_num(t['views']['high'])} views. "
            f"The biggest bet is {lead['creator']}.")
    checks = [p["creator"] for p in v["picks"] if p["status"] != "clear"]
    if checks:
        text += f" Please check {', '.join(checks)} before paying."
    if v["spend"] < 0.85 * v["budget"]:
        text += " I left money unspent rather than back creators who do not fit."
    if len(v["picks"]) < 3:
        text += " Few creators in my data suit this, so treat it as a starting point."
    if not brief["budget_stated"]:
        text += f" I assumed {inr(brief['budget'])}; tell me if it is different."
    return text


def clarifying_question(engine, brief, plan) -> dict | None:
    """Ask only when the answer would change the plan: solve it both ways and compare."""
    if "objective" in brief["asked"] or not plan["picks"]:
        return None
    other = dict(brief, objective="engagement" if brief["objective"] == "views" else "views")
    alt = candidates(engine, other)
    a = {plan["cands"].loc[r, "creator"] for r, _ in plan["picks"]}
    b = {alt.loc[r, "creator"] for r, _ in optimise(alt, other["budget"], other["include"], other["max_creators"])}
    if not b or len(a & b) / len(a | b) >= 0.6:
        return None
    brief["asked"].append("objective")
    return {"text": "One question, because it changes who I would pick: is this mainly about reach, "
                    "or about people reacting to it?",
            "options": ["Mainly reach", "Mainly engagement"]}


def respond(engine: Engine, message: str, brief: dict | None, previous: dict | None) -> dict:
    brief = {**new_brief(), **(brief or {})}
    had_plan = bool(brief["topics"])
    read = parse(message, had_plan)
    if read["intent"] == "reset":
        return {"reply": "Fresh start. What are you launching, and what can you spend?", "brief": new_brief(),
                "plan": None, "diff": None, "question": None}
    if read["intent"] == "unknown" or (not had_plan and "topics" not in read["patch"]):
        extra = parse_with_llm(message)
        read["patch"] = {**extra, **read["patch"]}
        if extra:
            read["intent"] = "update"

    known = set(engine.auditor.stats)
    missing = [c for c in read["creators"] if c not in known]
    if missing:
        return {"reply": f"I have no creator {', '.join(missing)} in my data.", "brief": brief,
                "plan": previous, "diff": None, "question": None}

    changed = apply_patch(brief, read["patch"])
    if brief["audience"] == "students" and brief["topics"] and "student" not in brief["topics"]:
        brief["topics"] = brief["topics"] + ["student"]
    if changed:
        brief["approved"] = False
    if not brief["goal"] and "topics" in changed:
        brief["goal"] = message.strip()[:300]
    if not brief["topics"]:
        budget = f" I have your budget as {inr(brief['budget'])}." if brief["budget_stated"] else ""
        return {"reply": "Happy to plan it. What are you selling, and to whom?" + budget, "brief": brief,
                "plan": None, "diff": None,
                "question": {"text": "", "options": ["A sunscreen for college students", "Wireless earbuds",
                                                     "A coding course", "A clothing brand"]}}

    plan = build_plan(engine, brief)
    view = plan["view"]
    if not view["picks"]:
        return {"reply": "Nothing fits those limits. Try a bigger budget, any format, or lifting a restriction.",
                "brief": brief, "plan": view, "diff": diff(previous, view), "question": None}
    d, question = diff(previous, view), None
    intent, focus = read["intent"], (read["creators"] or [None])[0]

    if intent == "why_not":
        reply = why_not(engine, plan, brief, focus)
    elif intent == "why":
        in_plan = [r for r, _ in picks_of(plan) if plan["cands"].loc[r, "creator"] == focus]
        row = plan["cands"].loc[in_plan[0]] if in_plan else best_option(plan["cands"], brief, focus)
        r = reasons(engine, row, brief)
        reply = f"{focus}: " + ". ".join(r["why"][:3]) + "." + (f" My doubt: {r['doubts'][0]}." if r["doubts"] else "")
    elif intent == "risks":
        reply = " ".join(view["risks"])
    elif intent == "given_up":
        reply = "I passed over " + "; ".join(f"{g['creator']} ({g['reason']})" for g in view["given_up"]) + "."
    elif intent == "approve":
        brief["approved"] = True
        conditions = [p["creator"] for p in view["picks"] if p["condition"]]
        reply = f"Approved: {inr(view['spend'])} across {len(view['picks'])} creators. You can download it now."
        if conditions:
            reply += f" Check {', '.join(conditions)} before paying them."
    elif intent == "unknown" and had_plan:
        reply = ("I did not catch that. You can ask \"why not G03?\", say \"cut the budget to 6 lakh\", "
                 "\"only Shorts\", \"smaller creators\", \"play it safer\", or \"approve\".")
    elif had_plan and d:
        reply = describe_change(d, view, brief)
    else:
        reply = summary(plan, brief)
        question = clarifying_question(engine, brief, plan)

    if intent in ("update", "why_not"):
        reply = llm.rephrase(reply) or reply
    return {"reply": reply, "brief": brief, "plan": view, "diff": d, "question": question}


def describe_change(d: dict, view: dict, brief: dict) -> str:
    parts = []
    if d["removed"]:
        parts.append("dropped " + ", ".join(d["removed"]))
    if d["added"]:
        parts.append("added " + ", ".join(d["added"]))
    if d["changed"]:
        parts.append("changed the spend on " + ", ".join(d["changed"]))
    what = "I " + "; ".join(parts) + "." if parts else "I checked, and the same plan is still the best one."
    a, b = d["views_before"], d["views_after"]
    if a and b:
        move = "stay about the same" if abs(b - a) / a < 0.03 else f"go from {short_num(a)} to {short_num(b)}"
        what += f" Expected views {move}."
    return what + f" Spend is now {inr(view['spend'])} of {inr(view['budget'])}."


def best_option(cands, brief, cid):
    """The creator's most valuable format that the budget can actually carry."""
    mine = cands[cands["creator"] == cid]
    affordable = mine[mine["price"] <= 0.35 * brief["budget"]]
    pool = affordable if len(affordable) else mine
    return pool.sort_values("value", ascending=False).iloc[0]


def why_not(engine, plan, brief, cid) -> str:
    cands, picks = plan["cands"], plan["picks"]
    if cid in {cands.loc[r, "creator"] for r, _ in picks}:
        return f"{cid} is already in the plan."
    mine = cands[cands["creator"] == cid]
    if mine.empty:
        return f"I cannot predict {cid}: too little history."
    best = best_option(cands, brief, cid)
    text = f"{cid} would cost {inr(best.price)} a post for about {short_num(best.mid)} views. "
    if best.why_out:
        text += f"They are out because {best.why_out}. "
    else:
        bar = min((cands.loc[r, "mid"] / cands.loc[r, "price"] for r, _ in picks), default=0)
        if best.price > 0.35 * brief["budget"]:
            text += "One post would take more than 35% of your budget. "
        elif best.fit["score"] < 0.4:
            text += "Their content is a weak match with your subject. "
        elif best.mid / best.price < bar:
            text += "Each rupee buys fewer views than with anyone I picked. "
        else:
            text += "It is close: once fit and trust are counted, others came out ahead. "
    if best.audit["notes"]:
        text += f"Worth knowing: {best.audit['notes'][0]}. "
    forced = dict(brief, include=brief["include"] + [cid], exclude=[c for c in brief["exclude"] if c != cid])
    alt = candidates(engine, forced)
    new = optimise(alt, forced["budget"], forced["include"], forced["max_creators"])
    names = {alt.loc[r, "creator"] for r, _ in new}
    if cid not in names:
        return text + "Even if you insist, one post does not fit this budget."
    dropped = sorted({cands.loc[r, "creator"] for r, _ in picks} - names)
    before = plan["view"]["total"]["views"]["mid"]
    after = simulate_total(alt, new)["views"]["mid"]
    text += (f"Forcing them in would {'drop ' + ', '.join(dropped) if dropped else 'keep everyone else'} and move "
             f"expected views from {short_num(before)} to {short_num(after)}. ")
    return text + f"Say \"add {cid}\" if you want that."
