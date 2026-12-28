import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import llm
from .config import EVAL_DIR, TODAY, WEB_DIR
from .copilot import new_brief, respond
from .data import load_creators, load_posts
from .planner import Engine


def _load_env() -> None:
    env = Path(__file__).resolve().parents[1] / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.strip().partition("=")
            if sep and not key.startswith("#") and value.strip():
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


_load_env()
app = FastAPI(title="Spend It Right")
ENGINE = Engine(load_posts(), load_creators())


class Message(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    brief: dict | None = None
    previous: dict | None = None


def _clean(brief: dict | None) -> dict | None:
    """The brief comes back from the browser, so keep only known keys with the expected types."""
    if brief is None:
        return None
    base = new_brief()
    out = {}
    for key, default in base.items():
        value = brief.get(key, default)
        if isinstance(default, list):
            ok = isinstance(value, list) and all(isinstance(v, str) for v in value)
        elif isinstance(default, bool):
            ok = isinstance(value, bool)
        elif isinstance(default, int):
            ok = isinstance(value, int) and not isinstance(value, bool)
        else:
            ok = value is None or isinstance(value, (str, int))
        out[key] = value if ok else default
    out["budget"] = max(10_000, min(out["budget"], 100_000_000))
    out["max_creators"] = max(4, min(out["max_creators"], 12))
    if out["price_mode"] not in ("blend", "followers", "views"):
        out["price_mode"] = "blend"
    if out["objective"] not in ("views", "engagement"):
        out["objective"] = "views"
    return out


@app.post("/api/chat")
def chat(m: Message):
    try:
        previous = m.previous if m.previous and isinstance(m.previous.get("picks"), list) else None
        return respond(ENGINE, m.message, _clean(m.brief), previous)
    except (KeyError, TypeError, ValueError) as e:
        print("bad request:", type(e).__name__, e)
        return JSONResponse({"detail": "I could not read that request. Start a new campaign."}, status_code=400)


@app.get("/api/health")
def health():
    return {"ok": True, "as_of": str(TODAY), "creators": len(ENGINE.auditor.stats),
            "language_model": llm.provider() or "built-in rules"}


@app.get("/api/evaluation")
def evaluation():
    f = EVAL_DIR / "results.json"
    return FileResponse(f) if f.exists() else JSONResponse({}, status_code=404)


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
