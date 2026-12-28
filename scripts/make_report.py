"""Builds docs/report.pdf (5 pages at most) and docs/presentation.pdf from eval/results.json.

    python scripts/make_report.py
"""
import json
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import (CondPageBreak, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
R = json.loads((ROOT / "eval" / "results.json").read_text())

AUTHOR = "Mohit Kumar Tiwary"
ENTRY = "Solo participant, team FeelTheCode"
COLLEGE = "Sikkim Manipal Institute of Technology"

INK, ACCENT, SOFT, TINT, LINE, PALE, WHITE, MUTED, AMBER = (colors.HexColor(c) for c in (
    "#1c1330", "#5b2be0", "#665d7c", "#efe9fd", "#ddd6ee", "#f8f6fe", "#ffffff", "#b9b1cc", "#9a5b00"))

E, V, CAL = R["errors"], R["model_vs"], R["calibration"]
PLAN, BL = R["plan_test"], R["plan_test"]["blend"]
MED = R["plan_test_median_scoring"]
LLM = R.get("llm_sample")
SPLIT = R["split"]
MODEL, AVG, SAME = E["trained model"], E["creator's recent average"], E["recent median, same format"]

# ---------------------------------------------------------------- report (A4)
WIDTH = 178  # usable width in mm

H1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=23, leading=27, textColor=INK)
LEAD = ParagraphStyle("lead", fontName="Helvetica", fontSize=12, leading=16, textColor=ACCENT, spaceAfter=5)
H2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=13.5, leading=17, textColor=ACCENT,
                    spaceBefore=11, spaceAfter=5)
H3 = ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=INK,
                    spaceBefore=6, spaceAfter=3)
P = ParagraphStyle("p", fontName="Helvetica", fontSize=10, leading=14, textColor=INK, spaceAfter=6)
B = ParagraphStyle("b", parent=P, leftIndent=12, bulletIndent=2, spaceAfter=3)
S = ParagraphStyle("s", parent=P, fontSize=8.5, leading=11.5, textColor=SOFT)
CAPTION = ParagraphStyle("cap", parent=S, alignment=1, spaceBefore=3)
C = ParagraphStyle("c", parent=P, fontSize=9, leading=11.5, spaceAfter=0)
BIG = ParagraphStyle("big", fontName="Helvetica-Bold", fontSize=19, leading=22, textColor=ACCENT, alignment=1)
SMALL = ParagraphStyle("small", parent=C, fontSize=8.3, leading=10.5, textColor=SOFT, alignment=1)


def p(text, style=P):
    return Paragraph(text, style)


def bullets(*items):
    return [Paragraph(i, B, bulletText="\u2022") for i in items]


def table(rows, widths, highlight=None):
    data = [[p(f"<b>{c}</b>" if i == 0 else str(c), C) for c in row] for i, row in enumerate(rows)]
    t = Table(data, colWidths=[w * mm for w in widths], hAlign="LEFT", repeatRows=1)
    style = [("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE), ("LINEABOVE", (0, 0), (-1, 0), 1.2, ACCENT),
             ("BACKGROUND", (0, 0), (-1, 0), TINT), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
    if highlight is not None:
        style.append(("BACKGROUND", (0, highlight), (-1, highlight), PALE))
    t.setStyle(TableStyle(style))
    return t


def stat_row(items):
    t = Table([[p(v, BIG) for v, _ in items], [p(label, SMALL) for _, label in items]],
              colWidths=[WIDTH / len(items) * mm] * len(items), hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE), ("LINEAFTER", (0, 0), (-2, -1), 2, WHITE),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, 0), 8),
                           ("BOTTOMPADDING", (0, -1), (-1, -1), 9)]))
    return t


def architecture():
    def box(title, text):
        return p(f"<b>{title}</b><br/>{text}", C)

    rows = [
        [box("Manager", "Types the goal in one or two sentences, then asks follow-ups: why not this creator, cut "
             "the budget, approve."), "", ""],
        [box("Conversation layer", "Rules and a language model turn the words into a campaign brief. "
             "Only rules read the budget. A reply that adds a new number is rejected."), "", ""],
        [box("Influencer Intel", "My trained model: expected views for each post, with an 80% range."),
         box("Trend Scout", "Weekly share of each topic, forecast four weeks ahead."),
         box("Campaign Auditor", "Unusual numbers, content labels and brand fit.")],
        [box("Planner", "Exact budget optimiser over creator, format and number of posts. Settles disagreements "
             "by fixed, stated rules."), "", ""],
        [box("One plan", "Who, how much, expected result and range, the reasons, what was given up and what would "
             "prove it wrong."), "", ""],
    ]
    t = Table(rows, colWidths=[WIDTH / 3 * mm] * 3, hAlign="LEFT")
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 4, WHITE),
             ("BACKGROUND", (0, 0), (-1, -1), TINT), ("LINEAFTER", (0, 2), (1, 2), 4, WHITE),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]
    style += [("SPAN", (0, r), (2, r)) for r in (0, 1, 3, 4)]
    t.setStyle(TableStyle(style))
    return t


def footer(c, doc):
    c.setStrokeColor(LINE)
    c.line(16 * mm, 13 * mm, A4[0] - 16 * mm, 13 * mm)
    c.setFont("Helvetica", 8)
    c.setFillColor(SOFT)
    c.drawString(16 * mm, 8.5 * mm, f"Spend It Right  |  {AUTHOR}  |  EnCode 2027, Round 1")
    c.drawRightString(A4[0] - 16 * mm, 8.5 * mm, str(doc.page))


def error_rows():
    names = [("My trained model", "trained model"), ("Creator's recent average (required)", "creator's recent average"),
             ("Creator's recent median", "creator's recent median"),
             ("Recent median, same format (harder)", "recent median, same format")]
    rows = [["Predictor", "Median log error", "Typical factor off", "My model's error reduction (95% CI)"]]
    for label, key in names:
        diff = "-" if key == "trained model" else (
            f"{V[key]['reduction']:.3f} ({V[key]['ci95'][0]:.3f} to {V[key]['ci95'][1]:.3f})")
        rows.append([label, f"{E[key]['median_log_error']:.3f}", f"{E[key]['typical_factor']:.2f}x", diff])
    return rows


def plan_rows():
    rows = [["How the test was run", "Median views ratio", "Win / tie / loss", "Real total inside 80% range"]]
    for m, label in [(BL, "Prices from followers and views (default)"), (PLAN["followers"], "Prices from followers only"),
                     (PLAN["views"], "Prices from usual views only"), (MED, "Default prices, scored on median post")]:
        rows.append([label, f"{m['median_ratio']}x", f"{m['wins']} / {m['ties']} / {m['losses']}",
                     f"{m['inside_range']} of {m['n']}"])
    return rows


def report():
    story = [
        p("Spend It Right", H1),
        p("A creator-campaign co-pilot that tells a brand manager whom to back, and why", LEAD),
        p(f"<b>{AUTHOR}</b>  \u00b7  {ENTRY}  \u00b7  {COLLEGE}", S),
        p("A brand manager types a goal such as <i>\"a sunscreen for college students, Rs 10 lakh\"</i>. My co-pilot "
          "replies with one spending plan: which creators to pay, how much to pay each one, the expected views (with "
          "an 80% range) and engagement, the reasons, what it passed over and what would prove it wrong. The manager "
          "can challenge the plan (<i>\"why not L06?\"</i>, <i>\"cut the budget to Rs 6 lakh\"</i>) and then approve "
          "it. There are no filters or forms."),
        stat_row([(f"{MODEL['typical_factor']}x", f"typical prediction error<br/>(recent average: {AVG['typical_factor']}x)"),
                  (f"{CAL['overall']:.1%}", "of real results fell inside<br/>the 80% range"),
                  (f"{BL['median_ratio']}x", "median views against buying<br/>the most-followed creators"),
                  (f"{SPLIT['test_posts']:,}", "later posts used to<br/>test the model")]),
        Spacer(1, 7),
    ]
    shot = DOCS / "screenshot.png"
    if shot.exists():
        w, h = ImageReader(str(shot)).getSize()
        story.append(Image(str(shot), width=165 * mm, height=165 * mm * h / w))
        story.append(p("The prototype. Creator names are replaced by codes, and prices are simulated.", CAPTION))

    story += [
        p("What makes it AI-native", H2),
        *bullets("<b>It gives a decision, not a list.</b> An optimiser divides the money using my model's predictions.",
                 "<b>It shows its disagreements.</b> When the agents disagree, the manager sees both sides and the ruling.",
                 "<b>It asks only when the answer matters.</b> It plans once for reach and once for engagement, and asks "
                 "which one you want only if the two plans pick clearly different creators.",
                 "<b>It states its limits.</b> Thin evidence, wide swings and simulated figures are labelled where they appear."),
        CondPageBreak(110 * mm), p("1. How it works", H2), architecture(),
        KeepTogether([
            p("How disagreements are settled", H3),
            table([["Situation", "Ruling"],
                   ["Good prediction, but the Auditor says <b>check</b>",
                    "At most one post, ranked 25% lower; payment waits for the check"],
                   ["Good prediction, but the Auditor says <b>hold</b> (betting, heavy call-out content or several "
                    "unusual signals)", "Left out; the manager is told why and can still add them"],
                   ["Trend Scout sees growth or decline",
                    "Ranking moves by at most 15%; predicted views are never edited"],
                   ["Strong reach, but weak brand fit",
                    "Ranking scales with fit (content labels and creator category)"]], [82, 96])]),
        Spacer(1, 5),
        p("<b>Budget rules:</b> no creator gets more than 35% of the budget, each gets one to three posts, a plan has "
          "at most eight creators, and a repeat post to the same audience counts for less (75% of the one before). I "
          "set these values by judgement; the model does not learn them. A language model (Gemini or Groq) "
          "reads unfamiliar wording and rephrases replies. If it is unavailable, built-in rules do both jobs, "
          "so the demo does not depend on any quota."),

        CondPageBreak(70 * mm), p("2. Data", H2),
        p("<b>Source:</b> the public repository github.com/bannushaxddd/indian-creator-lab (commit 6715b06). Its "
          "author collected the data with the YouTube Data API v3, with counts captured on 23 August 2026. It covers "
          "Indian tech, beauty, fashion and lifestyle creators, with about 50 recent videos for each. After cleaning, "
          "I have <b>3,417 posts from 78 creators</b>; 77 of them have enough history to be planned with."),
        table([["Item", "Real or simulated"],
               ["Views, likes, comments, duration, publish date, follower count", "Real (follower counts are rounded)"],
               ["Price of a creator's post", "<b>Simulated</b> from followers and usual views"],
               ["Brand, campaign goal and budget", "<b>Simulated</b>"],
               ["Topic and safety labels", "Derived by keyword rules from titles, tags and descriptions"]], [105, 73]),
        Spacer(1, 5),
        p("The project contains no names, handles, channel or video IDs, titles or descriptions. Creators appear as "
          "codes, and I did not contact anyone. The source repository has no licence file. I have included "
          "<font name='Courier'>scripts/collect_youtube.py</font>, which rebuilds the tables with your own API key."),

        CondPageBreak(75 * mm), p("3. The prediction model", H2),
        p("<b>Target:</b> how far a post's views will be from the creator's usual level (the log ratio to the median "
          "of their recent posts in the same format). This answers the manager's real question: will the next post "
          "do better or worse than usual?"),
        p("<b>Inputs, all known before the post goes live:</b> the creator's recent level, spread and momentum; "
          "posting rhythm; format and length; topics; how often and how well the creator has covered those topics; "
          "how each topic is doing across creators; follower count and category."),
        p("<b>Method:</b> three gradient-boosted quantile regressions (10th, 50th and 90th percentiles) with shallow "
          "trees and strong regularisation, because the data set is small. Conformalised quantile regression on the "
          "newest 400 training posts then sets the width of the 80% range. The model trains in seconds at start-up "
          "with fixed seeds. A second model predicts the engagement rate (median absolute error "
          f"{R['engagement_rate_mae']['model']:.2%}, against {R['engagement_rate_mae']['global median']:.2%} for a "
          "single overall figure)."),

        CondPageBreak(70 * mm), p("4. Test results: the four checks", H2),
        p("Check 1: testing on later posts", H3),
        p(f"I trained on {SPLIT['train_posts']:,} posts published before {SPLIT['cutoff']} and tested on "
          f"{SPLIT['test_posts']:,} later posts from {SPLIT['test_creators']} creators, using only features from "
          "earlier posts. \"Typical factor off\" is the multiple by which the middle prediction misses, high "
          "or low. The 95% intervals come from resampling whole creators."),
        p("Check 2: comparison with simple baselines", H3),
        table(error_rows(), [68, 30, 30, 50], highlight=1),
        Spacer(1, 5),
        p("My model clearly beats the creator's recent average and recent median. Against the recent median <i>of the "
          f"same format</i>, its gain is only {V['recent median, same format']['reduction']:.3f}, and the interval "
          "includes zero, so I have <b>not shown an improvement</b> over that rule. Most of my advantage over the "
          "required baseline comes from comparing like with like. On long videos, the simple median was more accurate "
          f"({R['errors_by_format']['long']['recent median, same format']['typical_factor']}x against "
          f"{R['errors_by_format']['long']['trained model']['typical_factor']}x)."),
    ]
    if LLM:
        rows = [["On the same sample", "Median log error", "Typical factor off"],
                *[[n, f"{LLM[k]['median_log_error']:.3f}", f"{LLM[k]['typical_factor']:.2f}x"] for n, k in
                  [("My trained model", "trained model"), ("Language-model guess", "language model guess"),
                   ("Recent median, same format", "recent median, same format"),
                   ("Creator's recent average", "creator's recent average")]]]
        story += [KeepTogether([
            p(f"I also gave a language model (Claude Sonnet) the same facts for a fixed random sample of {LLM['n']} "
              "test posts, without the results, and asked it to guess once."),
            table(rows, [80, 40, 40], highlight=1),
            Spacer(1, 5),
            p("On single-number guesses there is <b>no clear difference</b> between my model and the language model "
              "(the gap is within noise). I still use the trained model because its range is calibrated and tested, it is reproducible "
              "and free to run, and it cannot make up a figure."),
        ])]
    story += [
        KeepTogether([
            p("Check 3: do the ranges hold?", H3),
            p(f"The 80% range contained the real result <b>{CAL['overall']:.1%}</b> of the time (Shorts "
              f"{CAL['short']:.1%}, long videos {CAL['long']:.1%}); {CAL['below_range']:.0%} of results fell below it "
              f"and {CAL['above_range']:.0%} above. By category: "
              + ", ".join(f"{k} {v['coverage']:.0%} (n={v['n']})" for k, v in CAL["by_category"].items())
              + ". The ranges are honest but wide: the top is typically about "
              f"{CAL['median_high_over_low']:.0f} times the bottom.")]),
        KeepTogether([
            p("Check 4: my plan against the most-followed creators", H3),
            p(f"The model, auditor and trends used only posts from before {SPLIT['cutoff']}. I ran eight briefs at "
              f"Rs 6 lakh and Rs 10 lakh ({BL['n']} cases). Both strategies had the same budget, prices, eligible "
              "creators and per-creator limit, and were scored on each creator's real views on later posts of the "
              "same format (the average, except in the last row)."),
            table(plan_rows(), [72, 34, 30, 42], highlight=1)]),
        Spacer(1, 5),
        p("The advantage is modest and depends on the price assumption. Most losses and ties are in makeup, clothing "
          "and sunscreen, where only 6 to 10 creators qualify, so there is little room to choose differently. The 16 "
          "cases share creators, so they are not independent evidence. Viral posts raise some averages: scoring on "
          f"the median post keeps the ratio at {MED['median_ratio']}x, but the real total then falls inside the "
          f"predicted range in only {MED['inside_range']} of {MED['n']} cases. Only creators who posted again could "
          "be bought, so that every pick could be scored."),
        p(f"<b>Extra check for Trend Scout:</b> the mean error of its four-week topic forecast is "
          f"{R['trend_backtest']['holt']:.3f}, against {R['trend_backtest']['last_week']:.3f} for last week's value "
          f"and {R['trend_backtest']['8_week_mean']:.3f} for the eight-week mean ({R['trend_backtest']['n']} forecasts)."),

        CondPageBreak(75 * mm), p("5. Limits", H2),
        *bullets("All counts were recorded on one day. Older posts had longer to collect views, and both the view "
                 "counts of earlier posts and the follower counts date from after the day being simulated.",
                 "The posts are organic. Sponsored posts may perform worse, and I had no results for them.",
                 "The data covers 78 creators, on YouTube only, in India only. Beauty and lifestyle have few creators, "
                 "so those plans are thin.",
                 "Prices are simulated. Real quotes would change which creators are good value.",
                 "Topic and safety labels come from keyword rules, which can miss context and Hindi or regional wording.",
                 "Audience age and location are not public, so fit for \"college students\" rests on content, not on "
                 "audience data.",
                 "A flag means \"check this\", not that a creator has done something wrong."),
        KeepTogether([
            p("Next steps", H2),
            *bullets("Collect daily snapshots, so that every post is measured at the same age.",
                     "Add more beauty and lifestyle creators.",
                     "Replace simulated prices with real rate cards.",
                     "Learn from the results of approved campaigns.")]),
    ]
    doc = SimpleDocTemplate(str(DOCS / "report.pdf"), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=14 * mm, bottomMargin=18 * mm, title="Spend It Right: project report",
                            author=AUTHOR)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


# ---------------------------------------------------------------- slides (16:9)
W, Hh, M = 960, 540, 56


def text(c, x, top, width, content, size=16, color=INK, bold=False, align=0, leading=None):
    """Draws wrapped text whose top edge is at `top`; returns the y just below it."""
    style = ParagraphStyle("t", fontName="Helvetica-Bold" if bold else "Helvetica", fontSize=size,
                           leading=leading or size * 1.32, textColor=color, alignment=align)
    para = Paragraph(content, style)
    _, h = para.wrap(width, Hh)
    para.drawOn(c, x, top - h)
    return top - h


def card(c, x, y, w, h, fill=PALE, bar=None):
    c.setFillColor(fill)
    c.roundRect(x, y, w, h, 10, fill=1, stroke=0)
    if bar:
        c.setFillColor(bar)
        c.rect(x + 18, y + h - 4, 44, 4, fill=1, stroke=0)


def page(c, number, title, subtitle=None):
    c.setFillColor(WHITE)
    c.rect(0, 0, W, Hh, fill=1, stroke=0)
    c.setFillColor(ACCENT)
    c.rect(M, Hh - 40, 44, 5, fill=1, stroke=0)
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 30)
    c.drawString(M, Hh - 80, title)
    if subtitle:
        text(c, M, Hh - 92, W - 2 * M, subtitle, 15, SOFT)
    c.setFont("Helvetica", 9)
    c.setFillColor(SOFT)
    c.drawString(M, 20, f"Spend It Right  |  {AUTHOR}")
    c.drawRightString(W - M, 20, str(number))


def grid(c, top, rows, widths, size=14, highlight=1):
    cell = ParagraphStyle("g", fontName="Helvetica", fontSize=size, leading=size * 1.3, textColor=INK)
    t = Table([[Paragraph(f"<b>{v}</b>" if i == 0 else str(v), cell) for v in row] for i, row in enumerate(rows)],
              colWidths=widths)
    style = [("LINEBELOW", (0, 0), (-1, -1), 0.8, LINE), ("BACKGROUND", (0, 0), (-1, 0), TINT),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 12),
             ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]
    if highlight:
        style.append(("BACKGROUND", (0, highlight), (-1, highlight), PALE))
    t.setStyle(TableStyle(style))
    _, h = t.wrapOn(c, W, Hh)
    t.drawOn(c, M, top - h)
    return top - h


def slide_title(c):
    c.setFillColor(INK)
    c.rect(0, 0, W, Hh, fill=1, stroke=0)
    c.setFillColor(ACCENT)
    c.rect(M, 420, 70, 7, fill=1, stroke=0)
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 60)
    c.drawString(M, 335, "Spend It Right")
    text(c, M, 310, 640, "A creator-campaign co-pilot that tells a brand manager where the money should go, and why",
         22, WHITE)
    text(c, M, 150, 700, f"<b>{AUTHOR}</b>", 19, WHITE)
    text(c, M, 120, 700, f"{ENTRY}  \u00b7  {COLLEGE}", 14, MUTED)
    text(c, M, 96, 700, "EnCode 2027, Round 1", 14, MUTED)


def slide_problem(c, n):
    page(c, n, "The problem", "Brands pay creators before knowing whether the content will work.")
    items = [("Followers mislead", "A large follower count says little about who is still watching. Money goes to "
              "familiar names, and rising creators are missed."),
             ("Risk is hidden", "Trends fade before content goes live. Numbers may be inflated or incomplete, and "
              "the creator may not suit the brand."),
             ("Tools stop short", "Dashboards show more data but leave the decision, and its defence, to the "
              "manager.")]
    w = (W - 2 * M - 32) / 3
    for i, (head, detail) in enumerate(items):
        x = M + i * (w + 16)
        card(c, x, 110, w, 270, bar=ACCENT)
        y = text(c, x + 20, 350, w - 40, head, 21, bold=True)
        text(c, x + 20, y - 16, w - 40, detail, 17, SOFT)


def slide_product(c, n):
    page(c, n, "One sentence in, one plan out")
    shot = DOCS / "screenshot.png"
    if shot.exists():
        w, h = ImageReader(str(shot)).getSize()
        height = 395
        width = height * w / h
        x = W - M - width
        c.drawImage(str(shot), x, 45, width=width, height=height)
        c.setStrokeColor(LINE)
        c.rect(x, 45, width, height, fill=0, stroke=1)
    else:
        x = W - M
    col = x - M - 24
    y = 420
    for head, body in [("Who and how much", "The creators to pay, the amount for each and the number of posts."),
                       ("What to expect", "Expected views with an 80% range, and expected engagement."),
                       ("Why, and what to doubt", "The reasons for each pick, plus thin or shaky evidence."),
                       ("No forms", "If the goal is too vague, the co-pilot asks one question.")]:
        y = text(c, M, y, col, head, 16, ACCENT, bold=True)
        y = text(c, M, y - 3, col, body, 13.5, SOFT) - 18


def slide_how(c, n):
    page(c, n, "System architecture", "Three agents feed a single spending plan.")

    def box(x, y, w, h, head, body, fill=TINT, fg=INK, sub=SOFT):
        card(c, x, y, w, h, fill=fill)
        top = text(c, x + 14, y + h - 10, w - 28, head, 15, fg, bold=True)
        text(c, x + 14, top - 3, w - 28, body, 12, sub)

    def down(y):
        c.setFillColor(ACCENT)
        path = c.beginPath()
        path.moveTo(W / 2 - 9, y)
        path.lineTo(W / 2 + 9, y)
        path.lineTo(W / 2, y - 9)
        path.close()
        c.drawPath(path, fill=1, stroke=0)

    full = W - 2 * M
    third = (full - 24) / 3
    box(M, 358, full, 56, "Conversation layer",
        "Turns the manager's sentence into a campaign brief. A language model reads and rephrases, with rules as a fallback; it cannot add a number.")
    down(352)
    for i, (head, body) in enumerate([
            ("Influencer Intel", "A model I trained on real posts predicts each creator's next post, with a range."),
            ("Trend Scout", "Forecasts which topics are likely to grow over the next four weeks."),
            ("Campaign Auditor", "Flags unusual numbers and risky content, and scores brand fit.")]):
        box(M + i * (third + 12), 242, third, 96, head, body)
    down(236)
    box(M, 160, full, 62, "Planner",
        "Divides the budget exactly (a knapsack optimiser) and settles disagreements by stated rules.")
    down(154)
    box(M, 72, full, 68, "One plan the manager can question and approve",
        "Who, how much, expected result and range, reasons, what was given up and what would prove it wrong.",
        fill=INK, fg=WHITE, sub=MUTED)


def slide_colleague(c, n):
    page(c, n, "Conversational planning", "The plan adapts to plain-language requests.")
    grid(c, 400, [
        ["Manager", "Co-pilot"],
        ["\"We want to promote something to college students\"", "Asks what is being sold"],
        ["\"Why not L06?\"", "Shows cost, expected views, the audit concern and the effect of adding the creator"],
        ["\"Cut the budget to Rs 6,00,000\"", "Rebuilds the plan and lists what changed"],
        ["\"What could go wrong?\"", "States the view counts at which to review or stop a creator"],
        ["\"Approve\"", "Marks the plan approved, lists pending checks and offers a download"],
    ], [350, W - 2 * M - 350], size=17, highlight=0)


def slide_disagree(c, n):
    page(c, n, "Resolving agent disagreements", "Both sides and the ruling are shown; the manager decides.")
    grid(c, 395, [
        ["Situation", "Ruling"],
        ["Strong prediction, Auditor says <b>check</b>", "One post at most, ranked 25% lower; payment waits for the check"],
        ["Strong prediction, Auditor says <b>hold</b>", "Left out with the reason shown; the manager can still add the creator"],
        ["Trend Scout sees growth or decline", "Ranking moves by at most 15%; predicted views are never edited"],
        ["Strong reach, weak brand fit", "Ranking scales down with the fit score"],
    ], [340, W - 2 * M - 340], size=18, highlight=0)


def slide_accuracy(c, n):
    page(c, n, "Prediction accuracy",
         f"Temporal test on {SPLIT['test_posts']:,} later posts. Typical error factor (lower is better).")
    bars = [("My trained model", MODEL["typical_factor"], ACCENT),
            ("Creator's recent average", AVG["typical_factor"], MUTED),
            ("Creator's recent median", E["creator's recent median"]["typical_factor"], MUTED),
            ("Recent median, same format", SAME["typical_factor"], MUTED)]
    x0, full, y = M + 200, 300, 340
    for label, value, color in bars:
        text(c, M, y + 27, 195, label, 14.5, INK, bold=color == ACCENT)
        length = full * value / 2.2  # bars start at zero
        c.setFillColor(color)
        c.rect(x0, y, length, 36, fill=1, stroke=0)
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 15)
        c.drawString(x0 + length + 8, y + 13, f"{value:.2f}x")
        y -= 70
    x = 645
    card(c, x, 244, W - M - x, 150)
    text(c, x, 376, W - M - x, f"{CAL['overall']:.1%}", 48, ACCENT, bold=True, align=1, leading=56)
    text(c, x + 16, 305, W - M - x - 32, "of real results fell inside the 80% range", 15, SOFT, align=1)
    if LLM:
        card(c, x, 80, W - M - x, 148)
        text(c, x, 206, W - M - x,
             f"{LLM['trained model']['typical_factor']:.2f}x vs {LLM['language model guess']['typical_factor']:.2f}x",
             30, INK, bold=True, align=1, leading=36)
        text(c, x + 16, 155, W - M - x - 32,
             f"my model vs a language-model estimate ({LLM['n']} posts)", 14, SOFT, align=1)


def slide_plan(c, n):
    page(c, n, "Plan performance against follower-based buying",
         f"{BL['n']} campaign cases, real views on later posts, identical budgets and simulated prices.")
    card(c, M, 110, 260, 290)
    text(c, M, 362, 260, f"{BL['median_ratio']}x", 72, ACCENT, bold=True, align=1, leading=84)
    text(c, M + 22, 262, 216, "median views compared with buying the most-followed creators", 17, INK, align=1)
    text(c, M + 22, 172, 216, f"{BL['wins']} wins, {BL['ties']} ties, {BL['losses']} losses", 18, INK, bold=True,
         align=1)
    x = M + 280
    rows = [["Test variation", "Ratio", "W / T / L"]]
    for m, label in [(BL, "Default prices"), (PLAN["followers"], "Prices from followers only"),
                     (PLAN["views"], "Prices from usual views only"), (MED, "Scored on each creator's median post")]:
        rows.append([label, f"{m['median_ratio']}x", f"{m['wins']} / {m['ties']} / {m['losses']}"])
    c.saveState()
    c.translate(x - M, 0)
    widths = [W - M - x - 200, 90, 110]
    cell = ParagraphStyle("g2", fontName="Helvetica", fontSize=15, leading=20, textColor=INK)
    t = Table([[Paragraph(f"<b>{v}</b>" if i == 0 else v, cell) for v in row] for i, row in enumerate(rows)],
              colWidths=widths, rowHeights=[58] * 5)
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.8, LINE), ("BACKGROUND", (0, 0), (-1, 0), TINT),
                           ("BACKGROUND", (0, 1), (-1, 1), PALE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 12)]))
    _, h = t.wrapOn(c, W, Hh)
    t.drawOn(c, M, 400 - h)
    c.restoreState()


def slide_limits(c, n):
    page(c, n, "Limitations")
    items = [("Simulated inputs", "Prices, brands and campaigns are simulated. Views and engagement are real."),
             ("Data coverage", "78 Indian YouTube creators, one snapshot, organic posts only."),
             ("Model accuracy", "No clear gain over a same-format median or a language-model estimate."),
             ("Audit flags", "A flag is a prompt to check, not an accusation against a creator.")]
    w, h = (W - 2 * M - 18) / 2, 168
    for i, (head, detail) in enumerate(items):
        x = M + (i % 2) * (w + 18)
        y = 250 - (i // 2) * (h + 18)
        card(c, x, y, w, h, bar=AMBER)
        top = text(c, x + 20, y + h - 28, w - 40, head, 21, bold=True)
        text(c, x + 20, top - 14, w - 40, detail, 17, SOFT)


def slide_next(c, n):
    page(c, n, "Roadmap")
    y = 420
    for i, (head, body) in enumerate([
            ("Fairer measurement", "Daily snapshots, so every post is compared at the same age."),
            ("Wider coverage", "More beauty and lifestyle creators, and then Instagram."),
            ("Real prices and feedback", "Rate cards in place of simulated prices, and learning from approved campaigns.")]):
        c.setFillColor(ACCENT)
        c.circle(M + 20, y - 24, 20, fill=1, stroke=0)
        c.setFillColor(WHITE)
        c.setFont("Helvetica-Bold", 17)
        c.drawCentredString(M + 20, y - 30, str(i + 1))
        top = text(c, M + 58, y - 4, 760, head, 19, bold=True)
        text(c, M + 58, top - 4, 760, body, 15, SOFT)
        y -= 82
    card(c, M, 60, W - 2 * M, 90, fill=INK)
    text(c, M, 133, W - 2 * M, "Thank you", 26, WHITE, bold=True, align=1)
    text(c, M, 95, W - 2 * M, f"{AUTHOR}  \u00b7  {ENTRY}", 15, MUTED, align=1)


def deck():
    c = canvas.Canvas(str(DOCS / "presentation.pdf"), pagesize=(W, Hh))
    c.setTitle("Spend It Right")
    c.setAuthor(AUTHOR)
    slide_title(c)
    c.showPage()
    slides = [slide_problem, slide_product, slide_how, slide_colleague, slide_disagree, slide_accuracy,
              slide_plan, slide_limits, slide_next]
    for number, draw in enumerate(slides, 2):
        draw(c, number)
        c.showPage()
    c.save()


if __name__ == "__main__":
    DOCS.mkdir(exist_ok=True)
    report()
    deck()
    try:
        from pypdf import PdfReader
        pages = len(PdfReader(str(DOCS / "report.pdf")).pages)
        print(f"report.pdf: {pages} pages")
        if pages > 5:
            sys.exit("Report is over the 5-page limit.")
    except ImportError:
        print("Built. Check that report.pdf has 5 pages or fewer.")
