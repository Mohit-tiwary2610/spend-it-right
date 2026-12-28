# Spend It Right

**A creator-campaign co-pilot that tells a brand manager whom to back, and why.**

Built by **Mohit Kumar Tiwary** (solo participant, team FeelTheCode), Sikkim Manipal Institute of Technology,
for EnCode 2027, Round 1.

Say the campaign goal in a sentence. The co-pilot replies with who to pay, how much, the expected result with
a range, the reasons and the doubts. You can challenge the plan, change it and approve it.

![The prototype](docs/screenshot.png)

- Report: [`docs/report.pdf`](docs/report.pdf)
- Slides: [`docs/presentation.pdf`](docs/presentation.pdf)
- System design: [`docs/SYSTEM_DESIGN.md`](docs/SYSTEM_DESIGN.md)
- Data card: [`data/DATA_CARD.md`](data/DATA_CARD.md) (creator names are hidden and prices are simulated)

## Results at a glance

Trained on posts before 10 July 2026 and tested on 1,111 later posts.

| Check | Result |
|---|---|
| Typical prediction error, my model | 1.76x |
| Creator's recent average (required baseline) | 2.12x |
| Recent median of the same format | 1.74x (my model shows no gain over this) |
| Language-model guess, 200-post sample | 1.87x, against 1.82x for my model (no clear difference) |
| Real results inside the 80% range | 80.5% |
| My plan against buying the most-followed creators | 1.19x median views: 9 wins, 2 ties, 5 losses |

The report explains how each figure was measured and what it does not show.

## Run it locally

You need Python **3.12** or 3.11 and Git. The pinned libraries do not install on Python 3.14.

**Windows (PowerShell)**
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
python -m pytest -q
uvicorn app.main:app --reload
```

**macOS or Linux**
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 and type:
`We are launching a sunscreen for college students and we have ₹10 lakh`

### Optional language model

The app works without any key. To let a language model read unfamiliar wording and rephrase replies, copy
`.env.example` to `.env`, add a Gemini key (https://aistudio.google.com/apikey) or a Groq key, and restart.
`/api/health` then shows which provider has a key set. If a call fails, the terminal prints the reason and the
app carries on with its built-in rules. Never commit `.env`.

## Reproduce the results

```bash
python scripts/evaluate.py      # the four checks -> eval/results.json
python scripts/make_report.py   # rebuilds the report and slides from those results
```

## Deploy (Render, free)

1. Sign in at https://render.com with GitHub.
2. Choose *New -> Web Service* and select this repository. Render detects the `Dockerfile`.
3. Choose the **Free** instance type.
4. Optionally add `GEMINI_API_KEY` under *Environment*.
5. Deploy, then open `/api/health` and the home page.

A free service sleeps after 15 idle minutes and takes about a minute to wake.

## Use your own data

```powershell
copy channels.example.txt channels.txt    # then list the channels to collect
$env:YOUTUBE_API_KEY="your-key"
python scripts/collect_youtube.py channels.txt
$env:DATA_DIR="data_mine"; $env:EVAL_DIR="eval_mine"
python scripts/evaluate.py
```

Compare `eval_mine/results.json` with `eval/results.json`. To adopt the new data, replace the files in `data/`
and `eval/`, delete the two `llm_baseline_*` files, run `scripts/llm_baseline.py`, then `evaluate.py` and
`make_report.py`. The written conclusions in `make_report.py`, the data card and the results table above describe
the shipped data, so check each of them against the new numbers.

To go back to the shipped data, close the terminal or run `Remove-Item Env:DATA_DIR, Env:EVAL_DIR`.

## Build the submission ZIP

Save the demo video as `submission/demo.mp4`, put the two links in `submission/links.txt`, then run
`python scripts/make_submission.py`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `py` is not recognised | Reinstall Python with "Add python.exe to PATH" ticked |
| Running scripts is disabled | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once |
| `pip install` fails while building numpy or scipy | Your Python is too new; use 3.11 or 3.12 |
| `No module named app` | The terminal is not in the project folder |
| Port 8000 is in use | `uvicorn app.main:app --port 8001` |

## Project layout

```
app/        model, three agents, planner, conversation, API
web/        interface (plain HTML, CSS and JavaScript; no build step)
data/       anonymised posts and creators
scripts/    prepare data, collect data, evaluate, report, build submission
tests/      pytest
docs/       report, slides, system design
eval/       results and the language-model baseline
```
