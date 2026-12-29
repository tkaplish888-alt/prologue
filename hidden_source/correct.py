"""Version 4: correct the first model. SYNTHETIC DATA.

Step 1 fixes wrong answers: someone who typed "Google" and then said yes to
"Did an AI tool help you find us?" is relabeled from 0 (not AI) to 1 (AI), and
the model is trained again.

Step 2 fixes skipped surveys (label shift correction): the model learned from
people who answered, so it expects the same AI share among people who skipped.
This finds the share that best fits how the skippers behaved. It assumes AI
buyers who skip behave like AI buyers who answer.

No access to the truth: only signups.csv.

Run: python -m hidden_source.correct
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from sklearn.ensemble import GradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import StratifiedKFold, cross_val_predict, cross_val_score, train_test_split
from sklearn.pipeline import make_pipeline

from .generate import DATA, load_config
from .model import Result, clue_columns, fit_and_estimate, new_logistic_regression
from .survey import count_answers, unclear_only


def shift_to_fit(p: np.ndarray, learned_share: float, rounds: int = 5000) -> np.ndarray:
    """Adjust each skipper's probability until the group agrees with itself.

    `learned_share` is the AI share the model saw in training. Each round guesses
    the skippers' share, moves every probability to fit that guess, then uses the
    new average as the next guess. Stops when the share stops moving.
    """
    odds = p / (1 - p)
    learned_odds = learned_share / (1 - learned_share)
    share = learned_share
    for _ in range(rounds):
        shifted_odds = odds * (share / (1 - share)) / learned_odds
        adjusted = shifted_odds / (1 + shifted_odds)
        if abs(adjusted.mean() - share) < 1e-7:
            break
        share = adjusted.mean()
    return adjusted


def skipper_probabilities(result: Result) -> tuple[np.ndarray, np.ndarray]:
    """Each skipper's probability, before and after the correction."""
    p = result.model.predict_proba(clue_columns(result.skipped))[:, 1]
    return p, shift_to_fit(p, result.train["label"].mean())


def corrected_share(result: Result) -> float:
    """The AI share of all unclear sign-ups, with skipped surveys corrected.
    People who answered keep their label. Only skippers' probabilities move."""
    _, adjusted = skipper_probabilities(result)
    labels = pd.concat([result.train["label"], result.test["label"]])
    return float((labels.sum() + adjusted.sum()) / (len(labels) + len(adjusted)))


def share_from(model, unclear: pd.DataFrame) -> float:
    """The corrected AI share using any model, trained on every answer. Version 5
    uses it to compare the totals of the two models."""
    answered = unclear[unclear["survey_answer"] != ""]
    label = count_answers(unclear)["with_followup"].astype(int)
    model.fit(clue_columns(answered), label)
    p = model.predict_proba(clue_columns(unclear[unclear["survey_answer"] == ""]))[:, 1]
    return float((label.sum() + shift_to_fit(p, label.mean()).sum()) / len(unclear))


def corrected_range(unclear: pd.DataFrame, seed: int, repeats: int = 200) -> tuple[float, float]:
    """Re-pick the same number of sign-ups, allowing repeats, and redo everything:
    retrain, correct, estimate. Returns the middle 90% of the estimates.

    A wide range means the estimate depends on which sign-ups we happened to get.
    Like the survey's range, it measures luck, not bias.
    """
    rng = np.random.default_rng(seed)
    # Work out clues and labels once, then re-pick rows. Same steps as
    # fit_and_estimate and corrected_share, without redoing the slow parts.
    clues = clue_columns(unclear)
    answered = (unclear["survey_answer"] != "").to_numpy()
    label = np.zeros(len(unclear), dtype=int)
    label[answered] = count_answers(unclear)["with_followup"]
    shares = []
    for _ in range(repeats):
        picks = rng.integers(0, len(unclear), len(unclear))
        answers, skippers = picks[answered[picks]], picks[~answered[picks]]
        if label[answers].sum() < 2:
            # Too few AI answers to learn from, so nobody who skipped is counted.
            shares.append(label[answers].sum() / len(picks))
            continue
        train, _ = train_test_split(answers, test_size=0.2, random_state=seed,
                                    stratify=label[answers])
        model = new_logistic_regression().fit(clues.iloc[train], label[train])
        p = model.predict_proba(clues.iloc[skippers])[:, 1]
        adjusted = shift_to_fit(p, label[train].mean())
        shares.append((label[answers].sum() + adjusted.sum()) / len(picks))
    low, high = np.percentile(shares, [5, 95])
    return float(low), float(high)


def new_gradient_boosting(seed: int):
    """Many small trees in a row, each correcting the ones before it. It can learn
    combinations, such as "brand search AND first visit", without being told."""
    fill_blanks = SimpleImputer(strategy="mean", keep_empty_features=True)
    return make_pipeline(fill_blanks, GradientBoostingClassifier(random_state=seed))


def compare_models(unclear: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Five AUC scores per model, against the survey labels with the follow-up.

    The answers are split into five parts. Each model trains on four, is scored on
    the fifth, and the parts rotate. Both models get exactly the same splits.
    """
    answered = unclear[unclear["survey_answer"] != ""]
    label = count_answers(unclear)["with_followup"].astype(int)
    parts = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    models = {"logistic_regression": new_logistic_regression(),
              "gradient_boosting": new_gradient_boosting(seed)}
    return pd.DataFrame({name: cross_val_score(model, clue_columns(answered), label,
                                               cv=parts, scoring="roc_auc")
                         for name, model in models.items()})


def held_back_probabilities(unclear: pd.DataFrame, seed: int) -> tuple[np.ndarray, pd.Series]:
    """Each answerer's probability from a model that never trained on them, and
    their survey label."""
    answered = unclear[unclear["survey_answer"] != ""]
    label = count_answers(unclear)["with_followup"].astype(int)
    parts = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    p = cross_val_predict(new_logistic_regression(), clue_columns(answered), label,
                          cv=parts, method="predict_proba")[:, 1]
    return p, label


def calibration_table(p: np.ndarray, is_ai, groups: int = 5) -> pd.DataFrame:
    """Line people up by probability, cut them into equal groups, and compare what
    the model said with what happened. Trustworthy probabilities match."""
    group = pd.qcut(pd.Series(np.asarray(p)).rank(method="first"), groups, labels=False) + 1
    people = pd.DataFrame({"group": group, "said": np.asarray(p) * 100,
                           "happened": np.asarray(is_ai, dtype=float) * 100})
    table = people.groupby("group").mean()
    table.insert(0, "people", people.groupby("group").size())
    return table


def main() -> None:
    cfg = load_config()
    print("SYNTHETIC DATA. Unclear sign-ups only (recorded as Google or direct).")
    for level in cfg["strength"]:
        signups = unclear_only(pd.read_csv(DATA / level / "signups.csv", keep_default_na=False))
        answers = count_answers(signups)
        changed = (answers["with_followup"] & ~answers["simple"]).sum()
        before = fit_and_estimate(signups, cfg["seed"], "simple")
        after = fit_and_estimate(signups, cfg["seed"], "with_followup")
        print(f"\n=== {level.upper()}: {changed} labels changed from 0 to 1")
        print(f"Estimated share that started with AI: {before.share:.1%} before, {after.share:.1%} after")
        low, high = corrected_range(signups, cfg["seed"])
        print(f"With skipped surveys corrected too: {corrected_share(after):.1%}"
              f"  (range {low:.1%} to {high:.1%})")


if __name__ == "__main__":
    main()
