"""Version 5 of the hidden source model: the stress test. Uses hand-made data."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn", reason="needs hidden_source/requirements.txt")

from hidden_source.correct import compare_models
from hidden_source.grade import grade_warning
from hidden_source.generate import add_combinations, generate, generate_split, load_config
from hidden_source.model import clue_columns, fit_and_estimate, weights
from hidden_source.stress import (BELOW_SURVEY, VISIT_CLUES, company_config, estimates, hide_visits, keep_answers,
                                  mark_unknown_clues, reasons_not_to_answer, stress_config, transfer_share)
from test_hidden_source_model import toy


def test_keep_answers_erases_answers_but_removes_nobody():
    before = toy()
    after = keep_answers(before, 50, np.random.default_rng(0))
    kept = after["survey_answer"] != ""
    assert kept.sum() == 50 and len(after) == len(before)
    assert after.loc[kept, "survey_answer"].equals(before.loc[kept, "survey_answer"])


def test_keep_answers_refuses_to_invent_answers():
    with pytest.raises(ValueError, match="only 400 answers"):
        keep_answers(toy(), 401, np.random.default_rng(0))


def test_hidden_visits_leave_no_clue_behind():
    before = toy()
    after = hide_visits(before, 0.5, np.random.default_rng(0))
    hidden = after["pages_viewed"].isna()
    assert 0.4 < hidden.mean() < 0.6
    assert after.loc[hidden, VISIT_CLUES].isna().all().all()
    assert set(after.loc[hidden, "search_type"]) == {"unknown"}
    assert (after.loc[~hidden, VISIT_CLUES] == before.loc[~hidden, VISIT_CLUES]).all().all()
    assert after["survey_answer"].equals(before["survey_answer"])


def test_both_models_run_with_hidden_visits():
    signups = hide_visits(toy(), 0.5, np.random.default_rng(0))
    result = fit_and_estimate(signups, 0)
    p = result.model.predict_proba(clue_columns(signups))[:, 1]
    assert np.isfinite(p).all()
    # Everyone whose visit is hidden looks the same, so they get the same score.
    assert np.ptp(p[signups["pages_viewed"].isna()]) < 1e-9
    assert "visit_not_recorded" in weights(result.model).index
    assert compare_models(signups, 0).notna().all().all()


def test_stress_config_leaves_the_saved_settings_alone():
    cfg = load_config()
    changed = stress_config(cfg, 0.4)
    assert changed["strength"] == {"stress": 0.4}
    assert cfg == load_config()


def test_estimates_are_repeatable():
    signups = toy()
    a = estimates(signups, 0, repeats=10)
    assert a == estimates(signups, 0, repeats=10)
    assert a["low"] < a["model"] < a["high"]


def test_split_changes_only_ai_buyers_who_skip():
    cfg = load_config()
    cfg["days"] = 20
    normal, _ = generate("strong", cfg, 1)
    split, truth = generate_split(cfg, 0.0, 1)
    changed = (normal != split).any(axis=1)
    ai_skipped = (truth["true_source"] == "ai") & (normal["survey_answer"] == "")
    assert changed.any() and not changed[~ai_skipped].any()
    assert generate_split(cfg, 1.0, 1)[0].equals(normal)


def test_shop_settings_make_a_working_company_without_comparison_pages():
    cfg = company_config("shop")
    cfg["days"] = 5
    signups, truth = generate("stress", cfg, 1)
    assert set(truth["true_source"]) == {"ai", "google", "meta", "linkedin", "email"}
    clues = clue_columns(mark_unknown_clues("shop", signups))
    assert clues[["viewed_comparison", "review_site_visit"]].isna().all().all()
    assert (clues["visit_not_recorded"] == 0).all()


def test_transfer_ignores_the_second_company_survey():
    trained = fit_and_estimate(toy(), 0)
    other = toy(300)
    silent = other.assign(survey_answer="", followup_answer="")
    assert transfer_share(trained, other) == transfer_share(trained, silent)


def test_combinations_move_clues_without_adding_any():
    cfg = load_config()
    cfg["days"] = 20
    before, truth = generate("none", cfg, 1)
    after = add_combinations(before, truth, 1)
    ai = truth["true_source"] == "ai"
    assert after[~ai].equals(before[~ai])
    assert after.loc[ai, "viewed_comparison"].sum() == before.loc[ai, "viewed_comparison"].sum()
    together = after.loc[ai, "viewed_comparison"] & after.loc[ai, "first_visit"]
    assert together.sum() == after.loc[ai, "viewed_comparison"].sum()


def test_tool_refuses_few_answers_and_wide_ranges():
    def count(answers, low, high):
        return len(reasons_not_to_answer(answers, low, high, survey=0.16, model=0.30))

    assert count(500, 0.25, 0.35) == 0
    assert count(499, 0.25, 0.35) == 1
    assert count(2000, 0.10, 0.30) == 1
    assert count(100, 0.05, 0.60) == 2


def test_tool_refuses_when_the_model_falls_below_the_survey():
    """Plenty of answers and a narrow range, but the truth is 35%."""
    assert reasons_not_to_answer(1700, 0.048, 0.059, survey=0.16, model=0.053) == [BELOW_SURVEY]


def test_tool_cannot_catch_a_low_estimate_above_the_survey():
    """The known blind spot: the truth is 35%, but nothing visible says so."""
    assert reasons_not_to_answer(1700, 0.18, 0.25, survey=0.16, model=0.21) == []


def test_warning_counts_only_estimates_the_rule_lets_through():
    table = pd.DataFrame([
        # answers, low, high, survey, model, miss
        (1700, 5, 6, 16, 5, 30),    # shown, bad, below the survey: a catch
        (1700, 28, 34, 16, 31, 4),  # shown, usable, above the survey: quiet
        (1700, 20, 26, 25, 23, 2),  # shown, usable, below the survey: false alarm
        (100, 5, 6, 16, 5, 30),     # refused already, so not counted
    ], columns=["answers", "low", "high", "survey", "model", "model_miss"])
    assert grade_warning(table).tolist() == [4, 3, 1, 1, 2, 1]
