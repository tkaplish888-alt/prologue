"""Version 4 of the hidden source model: corrections. Uses small hand-made data."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("sklearn", reason="needs hidden_source/requirements.txt")

from hidden_source.correct import calibration_table, compare_models, corrected_range, corrected_share, shift_to_fit
from hidden_source.model import fit_and_estimate
from test_hidden_source_model import toy


def test_google_then_yes_becomes_an_ai_label():
    signups = toy()
    friend = signups["survey_answer"] == "a friend"
    signups["survey_answer"] = signups["survey_answer"].mask(friend, "Google")
    signups["followup_answer"] = np.where(friend & (signups.index % 2 == 0), "yes",
                                          np.where(friend, "no", ""))
    before = fit_and_estimate(signups, 0, "simple")
    after = fit_and_estimate(signups, 0, "with_followup")

    def labels(result):
        people = [result.train, result.test]
        return {i: label for part in people for i, label in part["label"].items()}

    old, new = labels(before), labels(after)
    changed = {i for i in old if old[i] != new[i]}
    assert changed == set(signups.index[signups["followup_answer"] == "yes"])
    assert all(new[i] == 1 for i in changed)


def test_shift_recovers_a_share_the_model_never_saw():
    """One yes/no clue: 80% of AI buyers show it, 20% of others. The model learned
    on a 20% AI group, but 60% of the people it scores started with AI."""
    rng = np.random.default_rng(0)
    is_ai = rng.random(20_000) < 0.6
    clue = rng.random(20_000) < np.where(is_ai, 0.8, 0.2)
    p = np.where(clue, 0.2 * 0.8 / (0.2 * 0.8 + 0.8 * 0.2), 0.2 * 0.2 / (0.2 * 0.2 + 0.8 * 0.8))
    assert p.mean() < 0.4
    assert shift_to_fit(p, 0.2).mean() == pytest.approx(0.6, abs=0.02)


def test_shift_changes_nothing_when_the_groups_match():
    p = np.array([0.1] * 50 + [0.5] * 50)
    assert shift_to_fit(p, p.mean()).mean() == pytest.approx(0.3, abs=0.001)


def test_shift_changes_nothing_when_the_clues_say_nothing():
    assert shift_to_fit(np.full(100, 0.2), 0.2).mean() == pytest.approx(0.2)


def test_range_is_repeatable_and_surrounds_the_estimate():
    signups = toy()
    low, high = corrected_range(signups, seed=0, repeats=20)
    assert (low, high) == corrected_range(signups, seed=0, repeats=20)
    assert low < corrected_share(fit_and_estimate(signups, 0, "with_followup")) < high


def test_boosting_finds_a_combination_that_logistic_regression_misses():
    """AI is named only when exactly one of two clues is present, so neither clue
    helps alone."""
    signups = toy(1500)
    one_of_two = signups["viewed_comparison"] ^ signups["first_visit"]
    signups["survey_answer"] = np.where(one_of_two, "ChatGPT", "a friend")
    scores = compare_models(signups, seed=0)
    assert len(scores) == 5
    assert scores["gradient_boosting"].mean() > 0.95
    assert scores["logistic_regression"].mean() < 0.65


def test_calibration_table_shows_overconfidence():
    """The model says 20% and 70%. The first group is right, the second is not."""
    p = np.array([0.2] * 10 + [0.7] * 10)
    happened = [1] * 2 + [0] * 8 + [1] * 4 + [0] * 6
    table = calibration_table(p, happened, groups=2)
    assert table["said"].tolist() == pytest.approx([20, 70])
    assert table["happened"].tolist() == pytest.approx([20, 40])
