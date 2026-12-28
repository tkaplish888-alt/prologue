"""Version 2: estimate the AI share by counting survey answers. SYNTHETIC DATA.

No model, and no access to the truth. Everything here uses only signups.csv.

Run: python -m hidden_source.survey
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .generate import DATA, load_config

# Checked from top to bottom, and the first match wins. AI tools come first, so
# "my coworker asked ChatGPT" counts as AI. Google comes before the bare word
# "ai", so "searched for ai writing tools on google" counts as Google.
RULES = [
    ("ai", r"chat ?gpt|perplexity|claude|gemini|copilot|ai answer|ai overview|ai assistant"),
    ("google", r"google|search engine"),
    ("ai", r"\bai\b"),
    ("linkedin", r"linked ?in"),
    ("meta", r"facebook|insta|\big\b"),
    ("podcast", r"podcast"),
    ("email", r"email|newsletter"),
    ("review_site", r"\bg2\b|capterra|review"),
    ("colleague", r"coworker|colleague|boss|my team"),
    ("friend", r"friend|word of mouth"),
]


def sort_answer(typed: str) -> str:
    """Turn one typed answer into a source, or "unsorted" if no rule fits."""
    for source, pattern in RULES:
        if re.search(pattern, typed.lower()):
            return source
    return "unsorted"


def unclear_only(signups: pd.DataFrame) -> pd.DataFrame:
    """Keep sign-ups recorded as Google or direct, where AI can hide."""
    return signups[signups["recorded_source"].isin(["google", "direct"])].reset_index(drop=True)


def count_answers(signups: pd.DataFrame) -> pd.DataFrame:
    """One row per person who answered, marked True if that count calls them AI."""
    answered = signups[signups["survey_answer"] != ""]
    named_ai = answered["survey_answer"].map(sort_answer) == "ai"
    return pd.DataFrame({
        "simple": named_ai,
        "with_followup": named_ai | (answered["followup_answer"] == "yes"),
    })


def bootstrap_range(says_ai: pd.Series, rng, repeats: int = 1000) -> tuple[float, float]:
    """Re-pick the same number of answers 1,000 times, allowing repeats, and
    return the middle 90% of the shares. Measures luck, not bias."""
    values = says_ai.to_numpy()
    picks = rng.integers(0, len(values), size=(repeats, len(values)))
    low, high = np.percentile(values[picks].mean(axis=1), [5, 95])
    return float(low), float(high)


def main() -> None:
    cfg = load_config()
    print("SYNTHETIC DATA. Unclear sign-ups only (recorded as Google or direct).")
    for level in cfg["strength"]:
        signups = unclear_only(pd.read_csv(DATA / level / "signups.csv", keep_default_na=False))
        answers = count_answers(signups)
        print(f"\n=== {level.upper()}: {len(answers)} of {len(signups)} answered the survey")
        for name in answers:
            low, high = bootstrap_range(answers[name], np.random.default_rng(cfg["seed"]))
            print(f"{name:14s} {answers[name].sum():4d} answers = {answers[name].mean():.1%}"
                  f"  (range {low:.1%} to {high:.1%})")


if __name__ == "__main__":
    main()
