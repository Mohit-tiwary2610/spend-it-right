# System design

```
 Manager (browser)
      |  one sentence; "why not L06?", "cut the budget", "approve"
      v
 FastAPI  /api/chat  (stateless: the brief and last plan travel with each request)
      |
 copilot.py ---- understand.py (rules) ---- llm.py (optional Gemini / Groq)
      |
      v
 planner.py : exact knapsack over (creator, format, number of posts)
      |            |                    |
 model.py       trends.py            audit.py
 Influencer     Trend Scout          Campaign Auditor
 Intel          weekly topic share   isolation forest + percentile rules,
 quantile GBM   damped Holt          safety labels, brand fit
      |            |                    |
      +------ data/posts.csv, data/creators.csv (anonymised) ------+
```

## What happens to one message
1. `understand.parse` turns it into an intent and a change to the brief. Budgets are read by rules only.
2. If the rules find nothing new and a key is set, the language model names the product; its answer is
   accepted only when it matches a fixed list.
3. `planner.candidates` prices each creator and format, predicts it, and asks the other two agents.
4. `planner.optimise` solves the allocation exactly (dynamic programming over 500 budget steps).
5. `planner.simulate_total` draws 4,000 scenarios for the range of the whole plan.
6. `copilot` writes reasons, disagreements, what was given up and what would prove the plan wrong,
   all from computed values. An optional rewrite is rejected if it contains a new number or creator code.

## Ranking value (not shown as a prediction)
`value = predicted views x (0.05 + 0.95 x fit^1.5) x trust x trend x repeat decay`

- fit: core category 0.5 (neighbouring category 0.25) plus up to 0.5 for posts on the product
- trust: clear 1.0, check 0.75, hold excluded unless the manager insists
- trend: bounded to 0.85 to 1.15
- for "engagement", views are multiplied by the predicted engagement rate
- for "play it safer", 0.7 x low estimate + 0.3 x middle is used

These weights are judgement, not learned. Change them in `app/planner.py` and `app/config.py`.

## Why these tools
| Tool | Why it earns its place |
|---|---|
| Quantile gradient boosting + conformal | Gives a range that was tested, on tabular data this small |
| Exact knapsack | Spending decisions must be repeatable and explainable |
| Isolation forest + percentiles | No labelled fraud data exists, so anomaly detection, worded as "check" |
| Damped Holt | Beat both naive forecasts in backtest; anything heavier is not justified |
| Language model | Wording only. It never produces a figure |

`tests/test_app.py::test_plan_changes_when_predictions_change` checks that the plan changes when the model's predictions change.
