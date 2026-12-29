"""Version 5: make the model's life harder, one way at a time. SYNTHETIC DATA.

Three things vary:
  strength   how differently AI buyers behave, from 0 (no difference) to 1
  answers    how many people answered the survey
  missing    the share of people whose visit wasn't recorded, such as those who
             declined cookies

This file changes the data and runs versions 2 to 4 on it. It never sees the
truth. grade.py compares the results with the truth.

Run: python -m hidden_source.grade --stress
"""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from .correct import corrected_range, corrected_share, shift_to_fit
from .generate import load_config
from .model import Result, clue_columns, fit_and_estimate
from .survey import count_answers

STRENGTHS = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
ANSWERS = [100, 250, 500, 1000, 2000]
MISSING = [0.0, 0.2, 0.4, 0.6]

# The normal settings give about 1,700 answers. Everyone answers a bit more often
# here, so there are at least 2,000 to choose from. AI buyers still answer half
# as often as most others.
ANSWER_BOOST = 1.35

# When the tool must say "I can't answer". Chosen 2026-12-29 from the stress test.
# 0.15 is 15 percentage points, or about 770 people out of 5,100 sign-ups.
MIN_ANSWERS = 500
MAX_RANGE_WIDTH = 0.15

VISIT_CLUES = ["first_visit", "earlier_touches", "days_to_signup", "viewed_comparison",
               "review_site_visit", "pages_viewed", "return_visits"]


def stress_config(cfg: dict, strength: float) -> dict:
    """The same company, with one clue strength and enough answers to choose from."""
    cfg = copy.deepcopy(cfg)
    cfg["strength"] = {"stress": strength}
    rates = cfg["survey"]["answer_rate"]
    cfg["survey"]["answer_rate"] = {s: rate * ANSWER_BOOST for s, rate in rates.items()}
    return cfg


def keep_answers(unclear: pd.DataFrame, how_many: int, rng) -> pd.DataFrame:
    """Keep this many survey answers, picked at random. Everyone else becomes
    someone who skipped. Nobody is removed."""
    answered = unclear.index[unclear["survey_answer"] != ""]
    if len(answered) < how_many:
        raise ValueError(f"only {len(answered)} answers, can't keep {how_many}")
    erase = unclear.index.difference(rng.choice(answered, how_many, replace=False))
    unclear = unclear.copy()
    unclear.loc[erase, ["survey_answer", "followup_answer"]] = ""
    return unclear


def hide_visits(unclear: pd.DataFrame, share: float, rng) -> pd.DataFrame:
    """Blank the website clues for a random share of people. We still know whether
    they arrived from Google or direct."""
    hidden = rng.random(len(unclear)) < share
    unclear = unclear.copy()
    unclear[VISIT_CLUES] = unclear[VISIT_CLUES].astype(float)
    unclear.loc[hidden, VISIT_CLUES] = np.nan
    unclear.loc[hidden, "landing_page"] = "unknown"
    searched = unclear["search_type"] != "not_a_search"
    unclear.loc[hidden & searched, "search_type"] = "unknown"
    return unclear


def estimates(unclear: pd.DataFrame, seed: int, repeats: int = 100) -> dict:
    """The survey count and the corrected model on one company, as shares."""
    low, high = corrected_range(unclear, seed, repeats)
    return {
        "survey": count_answers(unclear)["with_followup"].mean(),
        "model": corrected_share(fit_and_estimate(unclear, seed, "with_followup")),
        "low": low,
        "high": high,
    }


def company_config(name: str) -> dict:
    """The B2B company or the $180 shop, both with strong clues."""
    cfg = load_config({"b2b": "config.yaml", "shop": "shop.yaml"}[name])
    cfg["strength"] = {"stress": 1.0}
    return cfg


def mark_unknown_clues(company: str, signups: pd.DataFrame) -> pd.DataFrame:
    """The shop has no comparison pages or review-site visits to track."""
    if company == "shop":
        return signups.assign(viewed_comparison=np.nan, review_site_visit=np.nan)
    return signups


def transfer_share(trained: Result, unclear: pd.DataFrame) -> float:
    """Use one company's model on another company's sign-ups. The second company's
    survey answers aren't used. The AI share is adjusted the same way as for
    people who skipped, because two companies rarely have the same share."""
    p = trained.model.predict_proba(clue_columns(unclear))[:, 1]
    return float(shift_to_fit(p, trained.train["label"].mean()).mean())


BELOW_SURVEY = "the model finds fewer AI buyers than the survey does"


def reasons_not_to_answer(answers: int, low: float, high: float,
                          survey: float, model: float) -> list[str]:
    """Why the tool can't answer, or an empty list if it can. Shares run from 0 to 1.

    It uses only what a real company can see. An empty list means no problem was
    found, not that the estimate is right.
    """
    reasons = []
    if answers < MIN_ANSWERS:
        reasons.append(f"only {answers} survey answers, and it needs {MIN_ANSWERS}")
    if high - low > MAX_RANGE_WIDTH:
        reasons.append("the range is too wide to act on")
    # AI buyers usually answer less often than others, so adjusting for skipping
    # should raise the count. A lower count often means that AI buyers who skip
    # behave differently from those who answer.
    if model < survey:
        reasons.append(BELOW_SURVEY)
    return reasons
