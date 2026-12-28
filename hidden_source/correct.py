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

from .generate import DATA, load_config
from .model import Result, clue_columns, fit_and_estimate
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


def corrected_share(result: Result) -> float:
    """The AI share of all unclear sign-ups, with skipped surveys corrected.
    People who answered keep their label. Only skippers' probabilities move."""
    p = result.model.predict_proba(clue_columns(result.skipped))[:, 1]
    adjusted = shift_to_fit(p, result.train["label"].mean())
    labels = pd.concat([result.train["label"], result.test["label"]])
    return float((labels.sum() + adjusted.sum()) / (len(labels) + len(adjusted)))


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
        print(f"With skipped surveys corrected too: {corrected_share(after):.1%}")


if __name__ == "__main__":
    main()
