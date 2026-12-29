"""Version 6: the estimate for the ad account. SYNTHETIC DATA.

Runs before the agent wakes up. It trains the version 4 model on the shop's own
sales, applies version 5's "I can't answer" rule, and saves one small JSON file.
The agent's tool only reads that file, so the maths happens here and not inside
Claude.

No access to the truth: only what a real shop would have.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .correct import corrected_range, skipper_probabilities
from .model import fit_and_estimate
from .stress import reasons_not_to_answer
from .survey import count_answers, unclear_only

RECORDED_AS = {"google_search": "google", "direct": "direct"}


def load_account(data_dir: Path) -> pd.DataFrame:
    """The shop's sales in the layout versions 1 to 5 use."""
    data_dir = Path(data_dir)
    sales = pd.read_csv(data_dir / "conversions.csv", keep_default_na=False)
    visits = pd.read_csv(data_dir / "visits.csv", keep_default_na=False)
    steps = pd.read_csv(data_dir / "journeys.csv").groupby("conversion_id").size()
    table = sales.merge(visits, on="conversion_id", validate="one_to_one")
    return pd.DataFrame({
        "signup_id": table["conversion_id"],
        "date": table["date"],
        "recorded_source": table["last_touch"].replace(RECORDED_AS),
        "search_type": table["search_type"],
        "landing_page": table["landing_page"],
        "first_visit": table["first_visit"],
        # Tracked clicks before the last one.
        "earlier_touches": (table["conversion_id"].map(steps).fillna(0) - 1).clip(lower=0),
        "days_to_signup": table["days_to_purchase"],
        "viewed_comparison": np.nan,  # the shop has no comparison pages
        "review_site_visit": np.nan,  # and doesn't track review-site visits
        "pages_viewed": table["pages_viewed"],
        "return_visits": table["return_visits"],
        "survey_answer": table["self_reported"],
        "followup_answer": table["followup_answer"],
    })


def estimate_account(sales: pd.DataFrame, seed: int, repeats: int = 200) -> dict:
    """One estimate for the whole account. Shares run from 0 to 1.

    The model only looks at sales recorded as Google or direct, where AI hides.
    `ai_share` and `range` are then turned into shares of ALL sales, because
    that's what a budget decision needs.
    """
    unclear = unclear_only(sales)
    answers = count_answers(unclear)["with_followup"]
    result = {"label": "synthetic data", "period": [sales["date"].min(), sales["date"].max()],
              "sales": len(sales), "survey_answers": len(answers), "reliable": False}
    if answers.sum() < 5:
        return {**result, "reasons": [f"only {answers.sum()} survey answers name AI"]}

    fitted = fit_and_estimate(unclear, seed, "with_followup")
    _, skipped = skipper_probabilities(fitted)
    # Each unclear sale's chance of having started with AI: 0 or 1 for people who
    # answered, the model's adjusted probability for people who skipped.
    chance = pd.concat([answers.astype(float), pd.Series(skipped, index=fitted.skipped.index)])
    low, high = corrected_range(unclear, seed, repeats)
    reasons = reasons_not_to_answer(len(answers), low, high, answers.mean(), chance.mean())

    of_all = len(unclear) / len(sales)
    by_channel = chance.groupby(unclear["recorded_source"].replace({"google": "google_search"}))
    return {
        **result,
        "reliable": not reasons,
        "reasons": reasons,
        "ai_share": round(chance.mean() * of_all, 3),
        "range": [round(low * of_all, 3), round(high * of_all, 3)],
        "survey_share": round(answers.mean() * of_all, 3),
        # Where the AI sales were recorded. Adds up to 1.
        "taken_from": (by_channel.sum() / chance.sum()).round(2).to_dict(),
        # How much of each channel's recorded sales that is.
        "part_of_channel": by_channel.mean().round(2).to_dict(),
    }


def save_estimate(data_dir: Path, out_file: Path, seed: int) -> dict:
    """The weekly step: read the shop's files, estimate, save."""
    if (Path(data_dir) / "visits.csv").exists():
        result = estimate_account(load_account(data_dir), seed)
    else:
        result = {"reliable": False, "reasons": ["there is no website behavior data for this account"]}
    Path(out_file).write_text(json.dumps(result, indent=2))
    return result
