"""Re-run baseline 2 with your own Gemini or Groq key.

    set GEMINI_API_KEY=...            (PowerShell: $env:GEMINI_API_KEY="...")
    python scripts/llm_baseline.py

Writes eval/llm_baseline_questions.txt and eval/llm_baseline_guesses.csv, then
run  python scripts/evaluate.py  to score them. The model never sees real results.
"""
import re
import sys
import time
from pathlib import Path

import pandas as pd # type: ignore

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import llm  # noqa: E402
from app.config import EVAL_DIR, MATURE_DAYS, TEST_CUTOFF, TODAY  # noqa: E402
from app.data import load_creators, load_posts  # noqa: E402
from app.features import History, build_table  # noqa: E402
from app.llm_prompt import INSTRUCTIONS, line, sample  # noqa: E402
from app.main import _load_env  # noqa: E402

BATCH = 40


def main():
    _load_env()
    if not llm.provider():
        sys.exit("Set GEMINI_API_KEY or GROQ_API_KEY first (see .env.example).")
    posts, creators = load_posts(), load_creators()
    known = posts[posts["date"] <= pd.Timestamp(TODAY) - pd.Timedelta(days=MATURE_DAYS)]
    table = build_table(known, creators, History(known))
    lines = [line(r) for _, r in sample(table[table["date"] >= pd.Timestamp(TEST_CUTOFF)]).iterrows()]
    guesses = {}
    for i in range(0, len(lines), BATCH):
        reply = llm.complete(INSTRUCTIONS, "\n".join(lines[i:i + BATCH])) or ""
        guesses.update({q: int(g) for q, g in re.findall(r"(q\d{3})\s*,\s*(\d+)", reply)})
        print(f"{len(guesses)}/{len(lines)} answered")
        time.sleep(8)  # stay inside free-tier rate limits
    if len(guesses) < 50:
        sys.exit("Fewer than 50 answers, so nothing was saved. Check the key or wait and retry.")
    (EVAL_DIR / "llm_baseline_questions.txt").write_text(INSTRUCTIONS + "\n\n" + "\n".join(lines) + "\n")
    pd.DataFrame(sorted(guesses.items()), columns=["id", "guess"]).to_csv(
        EVAL_DIR / "llm_baseline_guesses.csv", index=False)
    print("Saved. Now run: python scripts/evaluate.py")


if __name__ == "__main__":
    main()
