"""Version 4: correct the first model. SYNTHETIC DATA.

Step 1 fixes wrong answers: someone who typed "Google" and then said yes to
"Did an AI tool help you find us?" is relabeled from 0 (not AI) to 1 (AI), and
the model is trained again. No access to the truth: only signups.csv.

Run: python -m hidden_source.correct
"""

from __future__ import annotations

import pandas as pd

from .generate import DATA, load_config
from .model import fit_and_estimate
from .survey import count_answers, unclear_only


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


if __name__ == "__main__":
    main()
