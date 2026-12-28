"""Reads a sentence or two from the manager into changes to the campaign brief. No forms."""
import json
import re

from . import llm

# product words -> (topics the posts should cover, creator categories with the core one first, label)
PRODUCTS = [
    (r"sun ?screen|spf|skin ?care|face ?wash|moisturi[sz]er|serum|acne|face cream", ["skincare"], ["beauty", "lifestyle"], "skincare"),
    (r"lipstick|make ?up|cosmetic|foundation|kajal|beauty", ["makeup"], ["beauty", "lifestyle", "fashion"], "makeup and beauty"),
    (r"shampoo|hair ?oil|hair ?care|conditioner|hair", ["haircare"], ["beauty", "lifestyle", "mens-fashion"], "haircare"),
    (r"perfume|deodorant|beard|grooming|trimmer|razor", ["grooming"], ["mens-fashion", "mens-lifestyle", "lifestyle"], "grooming"),
    (r"cloth|apparel|sneaker|shoes|fashion|jeans|t-?shirt|kurta|saree|jewel|watches", ["fashion"], ["fashion", "mens-fashion", "lifestyle"], "fashion"),
    (r"coding|programming|dsa|bootcamp|developer|ed-?tech|online course|placement|upskill", ["coding", "career"], ["coding"], "coding and careers"),
    (r"laptop|macbook|monitor|keyboard", ["laptops"], ["gadgets", "coding"], "laptops"),
    (r"earbuds|headphone|smart ?watch|speaker|gadget|charger|power ?bank|camera", ["gadgets"], ["gadgets"], "gadgets"),
    (r"\b(smart)?phones?\b|\bmobiles?\b|handset", ["phones"], ["gadgets"], "phones"),
    (r"\bai\b|chatbot|saas|software|productivity (app|tool)", ["ai"], ["coding", "gadgets"], "AI and software"),
    (r"gym|protein|fitness|workout|yoga|supplement", ["fitness"], ["lifestyle", "mens-fashion"], "fitness"),
    (r"snack|drink|beverage|food|chocolate|coffee|noodles", ["food", "lifestyle"], ["lifestyle"], "food and drink"),
    (r"bank|finance|invest|\bupi\b|credit card|insurance|trading app", ["finance"], ["coding", "gadgets", "lifestyle"], "finance"),
    (r"gaming|game\b", ["gaming"], ["gadgets"], "gaming"),
    (r"travel|hotel|luggage|trip", ["travel"], ["lifestyle"], "travel"),
]
CATEGORY_WORDS = {"beauty": r"beauty", "fashion": r"(?<!mens )(?<!men's )fashion", "lifestyle": r"lifestyle|vlog",
                  "mens-fashion": r"men'?s", "gadgets": r"gadget|tech review", "coding": r"coding|tech"}
AVOID_FLAG_WORDS = {"controversy": r"controvers|drama|roast|family", "politics": r"politic",
                    "crypto": r"crypto", "sponsored": r"sponsored|paid posts"}
CODE = re.compile(r"\b([BFLMGCT]\d{2})\b", re.I)


def parse_budget(text: str) -> int | None:
    t = text.lower().replace("rs.", "rs ").replace("inr", "rs ")
    m = re.findall(r"(\d+(?:\.\d+)?)\s*(crores?|cr\b|lakhs?|lacs?|l\b|k\b|thousand)", t)
    if m:
        n, unit = m[-1]
        mult = 1e7 if unit.startswith("c") else 1e3 if unit[0] in "kt" else 1e5
        return int(float(n) * mult)
    m = re.findall(r"(?:₹|rs\s?)\s*([\d,]+)", t) or re.findall(r"\b(\d{1,3}(?:,\d{2,3})+|\d{5,8})\b", t)
    if m:
        v = int(m[-1].replace(",", "") or 0)
        return v if v >= 1000 else None
    return None


def find_product(text: str):
    t = text.lower()
    hits = [p for p in PRODUCTS if re.search(p[0], t)]
    return hits[0] if hits else None


def parse(message: str, has_plan: bool) -> dict:
    """Rule-based reading of one message -> {intent, patch, creators, notes}."""
    t = message.lower().strip()
    codes = [c.upper() for c in CODE.findall(message)]
    patch, notes, intent = {}, [], "update"
    budget = parse_budget(message)
    if budget:
        patch["budget"] = budget

    if re.search(r"why not", t) and codes:
        return {"intent": "why_not", "patch": patch, "creators": codes}
    if re.search(r"\bwhy\b|explain|tell me (more )?about", t) and codes and not re.search(r"remove|drop|add", t):
        return {"intent": "why", "patch": patch, "creators": codes}
    if re.search(r"\bwrong\b|risk(s|y)?\b.*\?|\bworr(y|ied)\b|\bprove\b", t) and has_plan and not re.search(r"less risk|safer|avoid", t):
        return {"intent": "risks", "patch": patch, "creators": codes}
    if re.search(r"given? up|trade.?off|left out|missed|not chosen", t):
        return {"intent": "given_up", "patch": patch, "creators": codes}
    if re.fullmatch(r"(ok(ay)?[, ]*)?(approve|approved|go ahead|looks good|lock it( in)?|ship it)( (it|this|the plan))?[.! ]*", t):
        return {"intent": "approve", "patch": {}, "creators": []}
    if re.search(r"start (again|over)|new campaign|reset", t):
        return {"intent": "reset", "patch": {}, "creators": []}

    if codes and re.search(r"remove|drop|exclude|without|skip|no\b|not\b|don'?t", t):
        patch["exclude_add"] = codes
    elif codes and re.search(r"add|include|back|keep|want|use|anyway|insist", t):
        patch["include_add"] = codes

    product = find_product(t)
    negated = lambda pat: re.search(rf"\b(no|not|avoid|skip|without|exclude|don'?t (want|use))\b[^.,;]{{0,30}}({pat})", t)
    if product and not negated(product[0]):
        patch.update(topics=list(product[1]), categories=list(product[2]), product=product[3])
    if re.search(r"college|students?\b|campus|gen ?z|youth", t):
        patch["audience"] = "students"  # remembered even if the product is named later
    for cat, pat in CATEGORY_WORDS.items():
        if negated(pat):
            patch.setdefault("avoid_categories_add", []).append(cat)
    for flag, pat in AVOID_FLAG_WORDS.items():
        if negated(pat) or (flag == "controversy" and re.search(r"family[- ]?(friendly|brand|safe)|brand[- ]safe", t)):
            patch.setdefault("avoid_flags_add", []).append(flag)

    if re.search(r"(only|just|prefer|use) (youtube )?shorts|short[- ]form|no long", t):
        patch["format"] = "short"
    elif re.search(r"(only|just|prefer) long|long[- ]form|long videos|no shorts", t):
        patch["format"] = "long"
    elif re.search(r"any format|either format|both formats", t):
        patch["format"] = None
    if re.search(r"engagement|likes|comments|interaction|conversation", t):
        patch["objective"] = "engagement"
    elif re.search(r"reach|views|awareness|eyeballs", t):
        patch["objective"] = "views"
    if re.search(r"safe(r|ly)?\b|less risk|cautious|conservative|sure bet|can'?t (afford to )?fail", t):
        patch["cautious"] = True
    elif re.search(r"(more|take) risk|aggressive|upside|bold", t):
        patch["cautious"] = False
    if re.search(r"small(er)? creators|micro|nano|rising|up.?and.?coming|hidden gem", t):
        patch["max_followers"] = 1_000_000
    elif re.search(r"any size|big(ger)? creators", t):
        patch["max_followers"] = None
    if re.search(r"more creators|spread|diversif|don'?t put .* one", t):
        patch["max_creators_delta"] = 2
    elif re.search(r"fewer creators|less creators|concentrat|focus on a few", t):
        patch["max_creators_delta"] = -2
    if re.search(r"\bhindi\b", t):
        patch["language"] = "hi"
    elif re.search(r"\benglish\b", t):
        patch["language"] = "en"

    if not patch:
        intent = "unknown"
    return {"intent": intent, "patch": patch, "creators": codes}


def parse_with_llm(message: str) -> dict:
    """Ask a language model only when the rules found nothing. Its output is checked against fixed lists."""
    system = ("Read a brand manager's sentence about a creator campaign. Reply with JSON only: "
              '{"product_words": "what is being sold, in 1-3 common English words", "students": true|false, '
              '"objective": "views"|"engagement"|null, "cautious": true|false|null, "format": "short"|"long"|null, '
              '"prefers_small_creators": true|false, "wants_more_creators": true|false}. Never output numbers.')
    out = llm.complete(system, message)
    if not out:
        return {}
    try:
        data = json.loads(out[out.index("{"): out.rindex("}") + 1])
    except ValueError:
        return {}
    patch = {}
    product = find_product(str(data.get("product_words", "")))
    if product:
        patch.update(topics=list(product[1]), categories=list(product[2]), product=product[3])
        if data.get("students") is True:
            patch["audience"] = "students"
    if data.get("objective") in ("views", "engagement"):
        patch["objective"] = data["objective"]
    if data.get("cautious") is True:
        patch["cautious"] = True
    if data.get("format") in ("short", "long"):
        patch["format"] = data["format"]
    if data.get("prefers_small_creators") is True:
        patch["max_followers"] = 1_000_000
    if data.get("wants_more_creators") is True:
        patch["max_creators_delta"] = 2
    return patch
