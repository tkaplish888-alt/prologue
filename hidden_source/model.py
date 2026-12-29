"""Version 3: the first model. SYNTHETIC DATA.

Learns from people who answered the survey, using their website behavior, then
scores the people who skipped it. No access to the truth: only signups.csv.

Run: python -m hidden_source.model
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.tree import DecisionTreeClassifier

from .generate import DATA, load_config
from .survey import count_answers, unclear_only

# Every value gets its own yes/no column, including "unknown" search words.
# "search_not_a_search" means the person arrived direct, so recorded_source is
# left out: it would repeat the same clue.
SEARCH_TYPES = ["brand", "generic", "unknown", "not_a_search"]
LANDING_PAGES = ["product", "pricing", "blog", "homepage"]
YES_NO = ["first_visit", "viewed_comparison", "review_site_visit"]
NUMBERS = ["earlier_touches", "log_days_to_signup", "pages_viewed", "return_visits"]


def clue_columns(signups: pd.DataFrame) -> pd.DataFrame:
    """Turn the clues into numbers. IDs, dates and survey answers stay out.

    A clue we never saw stays blank (version 5). The model fills blanks with the
    average person it trained on, so a blank doesn't point either way.
    """
    clues = pd.DataFrame(index=signups.index)
    for value in SEARCH_TYPES:
        clues[f"search_{value}"] = signups["search_type"] == value
    for value in LANDING_PAGES:
        clues[f"landed_{value}"] = (signups["landing_page"] == value).astype(float).mask(
            signups["landing_page"] == "unknown")
    for name in YES_NO:
        clues[name] = signups[name]
    clues["earlier_touches"] = signups["earlier_touches"]
    # Log scale, so a few very slow buyers don't dominate.
    clues["log_days_to_signup"] = np.log1p(signups["days_to_signup"])
    clues["pages_viewed"] = signups["pages_viewed"]
    clues["return_visits"] = signups["return_visits"]
    # 1 for someone whose whole visit went unrecorded, such as cookies declined.
    clues["visit_not_recorded"] = signups["pages_viewed"].isna()
    return clues.astype(float)


def new_logistic_regression():
    """Number clues are put on one scale first (1 = a typical-sized difference),
    so their weights can be compared with each other."""
    fill_blanks = SimpleImputer(strategy="mean", keep_empty_features=True)
    fill_blanks.set_output(transform="pandas")
    scale = ColumnTransformer([("numbers", StandardScaler(), NUMBERS)],
                              remainder="passthrough", verbose_feature_names_out=False)
    return make_pipeline(fill_blanks, scale, LogisticRegression(max_iter=1000))


@dataclass
class Result:
    model: object             # the fitted logistic regression
    tree: object              # a tree with no size limit, to show overfitting
    train: pd.DataFrame       # 80% of the people who answered
    test: pd.DataFrame        # the 20% held back
    skipped: pd.DataFrame     # people who didn't answer
    share: float              # estimated AI share of all unclear sign-ups


def fit_and_estimate(unclear: pd.DataFrame, seed: int, count: str = "simple") -> Result:
    """Train on people who answered, then fill in the people who skipped.

    `count` picks the survey count that supplies the labels: "simple" (version 3)
    or "with_followup" (version 4, where "Google" then "yes" becomes AI).
    """
    answered = unclear[unclear["survey_answer"] != ""].copy()
    skipped = unclear[unclear["survey_answer"] == ""].copy()

    # The label: does this person's survey say AI?
    answered["label"] = count_answers(unclear)[count].astype(int)
    train, test = train_test_split(answered, test_size=0.2, random_state=seed,
                                   stratify=answered["label"])

    model = new_logistic_regression().fit(clue_columns(train), train["label"])
    tree = DecisionTreeClassifier(random_state=seed).fit(clue_columns(train), train["label"])

    # People who answered keep their answer. Everyone else gets a probability.
    ai_answers = answered["label"].sum()
    p = model.predict_proba(clue_columns(skipped))[:, 1]
    share = (ai_answers + p.sum()) / len(unclear)
    return Result(model, tree, train, test, skipped, float(share))


def weights(model) -> pd.DataFrame:
    """Each clue's weight, biggest first in either direction. `odds_times` is what
    the clue multiplies the odds of AI by: above 1 points to AI, below 1 away."""
    names = model[:-1].get_feature_names_out()
    table = pd.DataFrame({"weight": model[-1].coef_[0]}, index=names)
    table["odds_times"] = np.exp(table["weight"])
    return table.sort_values("weight", key=abs, ascending=False).round(2)


def main() -> None:
    cfg = load_config()
    print("SYNTHETIC DATA. Unclear sign-ups only (recorded as Google or direct).")
    for level in cfg["strength"]:
        signups = pd.read_csv(DATA / level / "signups.csv", keep_default_na=False)
        result = fit_and_estimate(unclear_only(signups), cfg["seed"])
        print(f"\n=== {level.upper()}: trained on {len(result.train)} answers "
              f"({result.train['label'].sum()} named AI), held back {len(result.test)}, "
              f"scored {len(result.skipped)} who skipped")
        print(f"Estimated share that started with AI: {result.share:.1%}")
        print(weights(result.model).to_string())


if __name__ == "__main__":
    main()
