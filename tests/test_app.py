"""python -m pytest -q"""
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import llm
from app.config import MATURE_DAYS, TODAY
from app.copilot import respond
from app.data import load_creators, load_posts
from app.features import History
from app.main import app, ENGINE
from app.planner import candidates, optimise
from app.understand import parse, parse_budget

GOAL = "We are launching a sunscreen for college students and we have ₹10 lakh"


@pytest.fixture(autouse=True)
def no_language_model(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)


def plan_for(message, brief=None, previous=None):
    return respond(ENGINE, message, brief, previous)


@pytest.mark.parametrize("text,value", [
    ("₹10 lakh", 1_000_000), ("Cut the budget to ₹6,00,000", 600_000), ("6L", 600_000),
    ("Rs 8,00,000", 800_000), ("50k", 50_000), ("1.5 crore", 15_000_000), ("I want 2 posts", None),
])
def test_budget_reading(text, value):
    assert parse_budget(text) == value


def test_approve_is_not_read_as_a_risk_question():
    assert parse("approve", True)["intent"] == "approve"


def test_vague_goal_gets_one_question_and_keeps_the_audience():
    first = plan_for("we want to promote something to college students")
    assert first["plan"] is None and "selling" in first["reply"]
    second = plan_for("a sunscreen, 10 lakh", first["brief"])
    assert second["brief"]["audience"] == "students" and second["plan"]["picks"]


def test_plan_respects_budget_and_limits():
    view = plan_for(GOAL)["plan"]
    assert 0 < view["spend"] <= 1_000_000
    assert all(p["spend"] <= 350_000 and 1 <= p["posts"] <= 3 for p in view["picks"])
    assert len({p["creator"] for p in view["picks"]}) == len(view["picks"]) <= 8
    assert all(p["low"] <= p["mid"] <= p["high"] for p in view["picks"])


def test_budget_cut_updates_the_plan():
    a = plan_for(GOAL)
    b = plan_for("Cut the budget to ₹6,00,000", a["brief"], a["plan"])
    assert b["plan"]["spend"] <= 600_000 and (b["diff"]["removed"] or b["diff"]["changed"])


def test_removed_creator_stays_out():
    a = plan_for(GOAL)
    gone = a["plan"]["picks"][0]["creator"]
    b = plan_for(f"remove {gone}", a["brief"], a["plan"])
    assert gone not in [p["creator"] for p in b["plan"]["picks"]]


def test_plan_changes_when_predictions_change():
    """The brief's core requirement: the trained model drives the allocation."""
    brief = plan_for(GOAL)["brief"]
    cands = candidates(ENGINE, brief)
    before = {cands.loc[r, "creator"] for r, _ in optimise(cands, brief["budget"], [])}
    worse = cands.copy()
    hit = worse["creator"].isin(before)
    worse.loc[hit, "value"] *= 0.05  # as if the model now expected far less of them
    after = {worse.loc[r, "creator"] for r, _ in optimise(worse, brief["budget"], [])}
    assert after != before


def test_history_never_includes_the_day_being_predicted_or_later():
    posts = load_posts()
    creators = load_creators()
    cutoff = pd.Timestamp(TODAY) - pd.Timedelta(days=60)
    full, past = History(posts), History(posts[posts["date"] < cutoff])
    cid = posts["creator"].iloc[-1]
    c = creators.loc[cid]
    args = (cid, cutoff, 1, 45, {"phones"}, c.followers, c.category)
    a, b = full.row(*args), past.row(*args)
    assert a == b
    assert MATURE_DAYS > 0


def test_shipped_data_holds_no_names_or_free_text():
    assert set(pd.read_csv("data/posts.csv").columns) == {
        "post", "creator", "date", "duration_sec", "is_short", "topics", "flags", "views", "likes", "comments"}
    assert pd.read_csv("data/creators.csv")["creator"].str.fullmatch(r"[BFLMGCT]\d{2}").all()


def test_language_model_cannot_add_numbers(monkeypatch):
    monkeypatch.setattr(llm, "complete", lambda s, u: "Expect 99 lakh views from G01.")
    assert llm.rephrase("Expect about 26 lakh views from G01.") is None
    monkeypatch.setattr(llm, "complete", lambda s, u: "G01 should bring roughly 26 lakh views.")
    assert llm.rephrase("Expect about 26 lakh views from G01.") is not None


def test_api():
    client = TestClient(app)
    assert client.get("/api/health").json()["ok"]
    assert "Spend It Right" in client.get("/").text
    r = client.post("/api/chat", json={"message": GOAL}).json()
    assert r["plan"]["picks"]
    assert client.post("/api/chat", json={"message": "approve", "brief": r["brief"],
                                          "previous": r["plan"]}).json()["brief"]["approved"]
    assert client.post("/api/chat", json={"message": ""}).status_code == 422
    junk = client.post("/api/chat", json={"message": GOAL, "brief": {"budget": "lots", "topics": 5}})
    assert junk.status_code == 200


def test_topic_words_need_the_right_context():
    """A celebrity interview is not career content, and 'subconscious programming' is not coding."""
    from scripts.prepare_data import TOPICS, labels
    assert "career" not in labels("jaya bachchan interview on the talk show", TOPICS)
    assert "coding" not in labels("subconscious programming and reprogramming your mind", TOPICS)
    assert "career" in labels("top 10 coding interview questions", TOPICS)
    assert "coding" in labels("dynamic programming in one video", TOPICS)
