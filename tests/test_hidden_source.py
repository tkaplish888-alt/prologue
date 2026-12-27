"""Version 1 of the hidden source model: the synthetic data is fair to learn from."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hidden_source.generate import generate, load_config
from hidden_source.grade import leak_check

CFG = load_config()
SEEDS = range(500, 510)


def test_same_seed_gives_same_data():
    a, truth_a = generate("weak", CFG)
    b, truth_b = generate("weak", CFG)
    assert a.equals(b) and truth_a.equals(truth_b)


def test_levels_share_the_same_buyers_and_survey():
    strong, truth_strong = generate("strong", CFG)
    none, truth_none = generate("none", CFG)
    assert truth_strong.equals(truth_none)
    assert strong["survey_answer"].equals(none["survey_answer"])


def test_signups_file_holds_no_truth():
    signups, truth = generate("strong", CFG)
    assert set(signups.columns) & set(truth.columns) == {"signup_id"}
    assert signups["signup_id"].is_unique


def test_none_level_gives_nothing_away():
    assert leak_check("none", CFG, SEEDS).between(0.48, 0.52).all()


@pytest.mark.parametrize("level", ["strong", "weak"])
def test_no_single_column_gives_the_answer_away(level):
    result = leak_check(level, CFG, SEEDS)
    assert result.max() < 0.75
    assert result[["signup_id", "date"]].between(0.48, 0.52).all()


def test_differences_grow_with_strength():
    weak, strong = (leak_check(x, CFG, SEEDS)["landing_page"] for x in ("weak", "strong"))
    assert 0.52 < weak < strong


def test_only_grade_reads_truth():
    for path in (ROOT / "hidden_source").glob("*.py"):
        if path.name != "grade.py":
            text = path.read_text()
            assert "read_csv" not in text or "truth.csv" not in text, path.name
