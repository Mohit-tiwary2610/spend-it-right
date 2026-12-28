"""Optional language model (Gemini or Groq), called over plain HTTPS.

It does two jobs only: read the manager's sentence, and reword the reply.
Every failure falls back to the built-in rules, so the app works with no key.
"""
import json
import os
import re
import urllib.request

TIMEOUT = 12


def provider() -> str | None:
    if os.getenv("GEMINI_API_KEY"):
        return "gemini"
    if os.getenv("GROQ_API_KEY"):
        return "groq"
    return None


def _post(url: str, headers: dict, body: dict) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json",
                                 "User-Agent": "spend-it-right", **headers})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r)


def complete(system: str, user: str) -> str | None:
    """One completion from whichever keys are set, trying Gemini then Groq."""
    if os.getenv("GEMINI_API_KEY"):
        try:
            model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
            out = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                        {"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
                        {"system_instruction": {"parts": [{"text": system}]},
                         "contents": [{"role": "user", "parts": [{"text": user}]}]})
            return "".join(p.get("text", "") for p in out["candidates"][0]["content"]["parts"])
        except Exception as e:  # any failure -> next provider, then rules
            print("gemini failed:", type(e).__name__, e)
    if os.getenv("GROQ_API_KEY"):
        try:
            out = _post("https://api.groq.com/openai/v1/chat/completions",
                        {"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"},
                        {"model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"), "temperature": 0.2,
                         "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            return out["choices"][0]["message"]["content"]
        except Exception as e:
            print("groq failed:", type(e).__name__, e)
    return None


NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def numbers_in(text: str) -> set:
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def rephrase(facts: str) -> str | None:
    """Friendlier wording. Rejected outright if it introduces any number not in the facts."""
    out = complete(
        "You are a capable media-planning colleague. Rewrite the message below in warm, direct, plain English, "
        "at most 90 words. Keep every creator code, figure and caveat exactly as written. No greeting or sign-off. Add no facts and no "
        "numbers. Return only the message.", facts)
    if not out or not numbers_in(out) <= numbers_in(facts):
        return None
    codes = lambda s: set(re.findall(r"\b[BFLMGCT]\d{2}\b", s))
    return out.strip() if codes(out) <= codes(facts) else None
