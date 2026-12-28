"""Version 2 of the hidden source model: counting survey answers."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hidden_source.survey import bootstrap_range, count_answers, sort_answer


@pytest.mark.parametrize("typed,source", [
    ("my coworker asked ChatGPT", "ai"),
    ("google's ai answer", "ai"),
    ("searched for ai writing tools on google", "google"),
    ("google i think", "google"),
    ("used some AI thing", "ai"),
    ("said it on email", "email"),
    ("can't remember", "unsorted"),
])
def test_sort_answer(typed, source):
    assert sort_answer(typed) == source


def test_followup_only_adds_people_who_said_yes():
    signups = pd.DataFrame({"survey_answer": ["ChatGPT", "Google", "Google", "a friend", ""],
                            "followup_answer": ["", "yes", "no", "", ""]})
    answers = count_answers(signups)
    assert len(answers) == 4  # the person who skipped isn't counted
    assert answers["simple"].sum() == 1
    assert answers["with_followup"].sum() == 2


def test_range_is_narrower_with_more_answers():
    def width(n):
        low, high = bootstrap_range(pd.Series([True, False, False, False] * n),
                                    np.random.default_rng(0))
        assert low < 0.25 < high
        return high - low
    assert width(500) < width(25)
