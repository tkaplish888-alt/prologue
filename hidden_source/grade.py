"""The only file allowed to open truth.csv. SYNTHETIC DATA.

Version 2 (add --survey) checks how far off the survey counts are.
Version 1 uses it for two checks on the unclear sign-ups (recorded as Google or
direct), where AI can hide:
  1. How do AI buyers differ from everyone else at each level?
  2. Does any single column give the answer away?

Run: python -m hidden_source.grade            (version 1)
     python -m hidden_source.grade --survey   (version 2)
"""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from .generate import DATA, generate, load_config
from .survey import bootstrap_range, count_answers, sort_answer, unclear_only

CHECK_SEEDS = range(100, 120)  # 20 fresh company histories
SURVEY_SEEDS = range(200, 210)  # 10 more, for grading the survey
SURVEY_COLUMNS = ["survey_answer", "followup_answer"]


def load_with_truth(level: str) -> pd.DataFrame:
    folder = DATA / level
    signups = pd.read_csv(folder / "signups.csv", keep_default_na=False)
    return signups.merge(pd.read_csv(folder / "truth.csv", keep_default_na=False),
                         on="signup_id", validate="one_to_one")


def differences(df: pd.DataFrame) -> pd.DataFrame:
    """Each clue as a percentage of AI buyers and of everyone else."""
    seen = df["search_type"].isin(["brand", "generic"])
    clues = pd.DataFrame({
        "Searched the brand name*": (df["search_type"] == "brand").where(seen),
        "Landed on product or pricing": df["landing_page"].isin(["product", "pricing"]),
        "Signed up on first visit": df["first_visit"],
        "No earlier ad or email clicks": df["earlier_touches"] == 0,
        "Signed up within 3 days": df["days_to_signup"] <= 3,
        "Viewed a comparison page": df["viewed_comparison"],
        "Came via a review site": df["review_site_visit"],
        "Viewed more than 6 pages": df["pages_viewed"] > 6,
    }).astype(float)
    is_ai = df["true_source"] == "ai"
    return pd.DataFrame({"ai": clues[is_ai].mean() * 100,
                         "everyone_else": clues[~is_ai].mean() * 100}).round(1)


def auc(score: pd.Series, is_ai: pd.Series) -> float:
    """Chance that a random AI buyer scores above a random other buyer.
    0.5 is a coin flip, 1.0 is perfect."""
    ranks = score.rank()
    n_ai, n_other = is_ai.sum(), (~is_ai).sum()
    return (ranks[is_ai].sum() - n_ai * (n_ai + 1) / 2) / (n_ai * n_other)


def one_column_auc(df: pd.DataFrame, column: str) -> float:
    """How well one column alone picks out AI buyers.

    Learn the AI rate for each value on half the rows, then test on the other
    half, so a column can't look good by memorizing.
    """
    values = df[column]
    if column == "signup_id":
        values = values.str[1:].astype(int)
    elif column == "date":
        values = pd.to_datetime(values).astype("int64")
    if values.nunique() > 20 and pd.api.types.is_numeric_dtype(values):
        values = pd.qcut(values, 10, labels=False, duplicates="drop")
    is_ai = df["true_source"] == "ai"
    learn = np.random.default_rng(0).random(len(df)) < 0.5
    rates = is_ai[learn].groupby(values[learn]).mean()
    score = values[~learn].map(rates).astype(float).fillna(is_ai[learn].mean())
    return auc(score, is_ai[~learn])


def leak_check(level: str, cfg: dict, seeds=CHECK_SEEDS) -> pd.Series:
    """Average one-column AUC over fresh histories. Survey answers are left out:
    they are supposed to point at the source."""
    runs = []
    for seed in seeds:
        signups, truth = generate(level, cfg, seed)
        df = unclear_only(signups.merge(truth, on="signup_id"))
        columns = [c for c in signups.columns if c not in SURVEY_COLUMNS]
        runs.append({c: one_column_auc(df, c) for c in columns})
    return pd.DataFrame(runs).mean().round(3)


def grade_survey(level: str, cfg: dict, seeds=SURVEY_SEEDS) -> pd.DataFrame:
    """One row per fresh history: the true AI share, and each survey count's
    share, range and miss, all in percentage points."""
    rows = []
    for seed in seeds:
        signups, truth = generate(level, cfg, seed)
        df = unclear_only(signups.merge(truth, on="signup_id"))
        true_share = (df["true_source"] == "ai").mean()
        answered = df[df["survey_answer"] != ""]
        sorted_right = (answered["survey_answer"].map(sort_answer)
                        == answered["answer_meaning"].replace("vague", "unsorted"))
        row = {"seed": seed, "answers": len(answered), "true": true_share * 100,
               "sorted_right": sorted_right.mean() * 100}
        for name, says_ai in count_answers(df).items():
            low, high = bootstrap_range(says_ai, np.random.default_rng(seed))
            row[name] = says_ai.mean() * 100
            row[f"{name}_miss"] = (says_ai.mean() - true_share) * 100
            row[f"{name}_width"] = (high - low) * 100
            row[f"{name}_truth_in_range"] = low <= true_share <= high
        rows.append(row)
    return pd.DataFrame(rows).set_index("seed")


def survey_main() -> None:
    cfg = load_config()
    print("SYNTHETIC DATA. Survey counts against the truth, unclear sign-ups only.")
    for level in cfg["strength"]:
        print(f"\n=== {level.upper()}")
        print(grade_survey(level, cfg).astype(float).round(1).T.to_string())


def main() -> None:
    cfg = load_config()
    print("SYNTHETIC DATA. Unclear sign-ups only (recorded as Google or direct).")
    for level in cfg["strength"]:
        df = unclear_only(load_with_truth(level))
        share = (df["true_source"] == "ai").mean()
        print(f"\n=== {level.upper()}: {len(df)} sign-ups, {share:.1%} started with AI")
        print(differences(df).to_string())
        print("* only where the search words are visible")
        print("\nOne column alone, 0.5 = coin flip (average of 20 histories):")
        print(leak_check(level, cfg).sort_values(ascending=False).to_string())


if __name__ == "__main__":
    survey_main() if "--survey" in sys.argv else main()
