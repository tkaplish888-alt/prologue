"""Version 5 of the hidden source model: the stress test. Uses hand-made data."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("sklearn", reason="needs hidden_source/requirements.txt")

from hidden_source.correct import compare_models
from hidden_source.generate import generate, generate_split, load_config
from hidden_source.model import clue_columns, fit_and_estimate, weights
from hidden_source.stress import VISIT_CLUES, estimates, hide_visits, keep_answers, stress_config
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
