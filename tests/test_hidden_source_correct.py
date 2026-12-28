"""Version 4 of the hidden source model: corrections. Uses small hand-made data."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("sklearn", reason="needs hidden_source/requirements.txt")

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
