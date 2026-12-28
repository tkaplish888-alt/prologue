"""Version 3 of the hidden source model: the first model.

Uses small hand-made data, not the synthetic company, with one planted clue.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn", reason="needs hidden_source/requirements.txt")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hidden_source.model import clue_columns, fit_and_estimate, weights


def toy(n: int = 600) -> pd.DataFrame:
    """Comparison-page viewers name ChatGPT 80% of the time, others 10%.
    Every third person skipped the survey."""
    rng = np.random.default_rng(0)
    compared = rng.random(n) < 0.5
    named_ai = rng.random(n) < np.where(compared, 0.8, 0.1)
    answer = np.where(named_ai, "ChatGPT", "a friend")
    answer[::3] = ""
    return pd.DataFrame({
        "signup_id": [f"s{i}" for i in range(n)], "date": "2026-09-01",
        "recorded_source": "google",
        "search_type": rng.choice(["brand", "generic", "unknown"], n),
        "landing_page": rng.choice(["product", "pricing", "blog", "homepage"], n),
        "first_visit": rng.random(n) < 0.5, "earlier_touches": rng.poisson(1, n),
        "days_to_signup": rng.integers(0, 30, n), "viewed_comparison": compared,
        "review_site_visit": rng.random(n) < 0.5, "pages_viewed": rng.integers(1, 9, n),
        "return_visits": rng.poisson(1, n), "survey_answer": answer, "followup_answer": "",
    })


def test_clues_leave_out_ids_dates_and_answers():
    signups = toy()
    changed = signups.assign(signup_id="x", date="2030-01-01", survey_answer="G2",
                             followup_answer="yes")
    pd.testing.assert_frame_equal(clue_columns(signups), clue_columns(changed))


def test_finds_the_planted_clue_and_fills_in_people_who_skipped():
    result = fit_and_estimate(toy(), seed=0)
    assert weights(result.model).index[0] == "viewed_comparison"
    assert (len(result.train), len(result.test), len(result.skipped)) == (320, 80, 200)
    assert not set(result.train["signup_id"]) & set(result.test["signup_id"])
    assert result.share == pytest.approx(0.45, abs=0.06)  # half at 80%, half at 10%


def test_version_3_ignores_the_followup():
    signups = toy()
    said_yes = signups.assign(followup_answer=np.where(signups["survey_answer"] == "a friend", "yes", ""))
    assert fit_and_estimate(signups, 0).share == fit_and_estimate(said_yes, 0).share
