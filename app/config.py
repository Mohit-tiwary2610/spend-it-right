"""Every tunable constant in one place, so judges can see (and change) each assumption."""
import json
import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / os.getenv("DATA_DIR", "data")  # point at data_mine/ after collecting your own
EVAL_DIR = ROOT / os.getenv("EVAL_DIR", "eval")
WEB_DIR = ROOT / "web"

_META = json.loads((DATA_DIR / "meta.json").read_text())
TODAY = date.fromisoformat(_META["as_of"])  # the data snapshot date; the prototype plans "as of" this day
MATURE_DAYS = 7                  # posts younger than this are still collecting views
TEST_CUTOFF = date.fromisoformat(_META["test_cutoff"])  # evaluation: fit on earlier, test on later
CAL_POSTS = 400                  # newest pre-cutoff posts held out to calibrate the 80% range
RECENT = 10                      # "recent" = a creator's last N posts
MIN_HISTORY = 3                  # fewer earlier posts than this -> no prediction
SEED = 7

DEFAULT_BUDGET = 1_000_000       # Rs 10,00,000, the brief's example
MAX_CREATORS = 8
MIN_CREATORS = 4
MAX_POSTS_PER_CREATOR = 3
MAX_SHARE_PER_CREATOR = 0.35
REPEAT_DECAY = 0.75              # the 2nd post to one audience is worth 75% of the 1st, and so on
