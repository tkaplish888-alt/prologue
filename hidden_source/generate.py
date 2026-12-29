"""Version 1: invent a company's sign-ups. SYNTHETIC DATA.

Writes two files for each difficulty level (strong, weak, none):
  signups.csv  the clues and survey answers a real company would have
  truth.csv    where each sign-up really started. Only grade.py may open it.

Run: python -m hidden_source.generate
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

HERE = Path(__file__).parent
DATA = HERE / "data"

# What people type, grouped by what they mean. Some are traps for keyword rules:
# "ai writing tools on google" means Google, "google's ai answer" means AI.
TYPED = {
    "ai": ["ChatGPT", "chat gpt", "asked chatgpt for content tools", "my coworker asked ChatGPT",
           "Perplexity", "claude suggested you", "an AI assistant", "google's ai answer",
           "chatgtp recommended it", "gemini"],
    "google": ["Google", "google", "google i think", "googled it", "Google search",
               "searched for ai writing tools on google", "search engine", "gogle"],
    "linkedin": ["LinkedIn", "linkedin post", "saw an ad on linked in", "LI"],
    "meta": ["Instagram", "facebook ad", "insta", "saw you on IG"],
    "email": ["your newsletter", "email", "got an email from you"],
    "podcast": ["podcast", "heard you on a podcast", "a marketing podcast, forget which"],
    "friend": ["a friend", "friend told me", "word of mouth"],
    "colleague": ["coworker", "my boss sent it", "someone on my team", "colleague uses it"],
    "review_site": ["G2", "g2 reviews", "Capterra", "a review site"],
    "vague": ["online", "internet", "can't remember", "not sure", "around"],
}


def load_config(name: str = "config.yaml") -> dict:
    return yaml.safe_load((HERE / name).read_text())


def blend(everyone, ai, strength: float):
    """Move a chance from 'like everyone else' (0) towards 'like an AI buyer' (1)."""
    if isinstance(ai, dict):
        return {k: blend(everyone[k], ai[k], strength) for k in ai}
    return (1 - strength) * everyone + strength * ai


def pick_behavior(source: str, strength: float, cfg: dict, rng) -> tuple[dict, dict]:
    """Return the recording chances and clue chances one buyer follows.

    An AI buyer starts as a copy of a random non-AI buyer, then moves away from
    that copy by `strength`. At 0 the copy is exact, so there is nothing to find.
    """
    recorded, clues = cfg["recorded_as"], cfg["clues"]
    if source != "ai":
        return recorded[source], clues[source]

    # Copy only buyers who also end up as Google or direct, where AI hides.
    others = [s for s in clues if s != "ai"]
    unclear = {s: recorded[s]["google"] + recorded[s]["direct"] for s in others}
    weights = np.array([cfg["signups_per_day"][s] * unclear[s] for s in others])
    copy = others[rng.choice(len(others), p=weights / weights.sum())]
    copied_record = {k: recorded[copy][k] / unclear[copy] for k in ("google", "direct")}
    return (blend(copied_record, recorded["ai"], strength),
            blend(clues[copy], clues["ai"], strength))


def make_clues(source: str, strength: float, cfg: dict, rng) -> dict:
    """Draw what the website would have seen for one sign-up."""
    record, chance = pick_behavior(source, strength, cfg, rng)
    broken = cfg["broken_tracking"]

    roll = rng.random()
    if roll < record["google"]:
        recorded_source = "google"
    elif roll < record["google"] + record["direct"] or source == "ai":
        recorded_source = "direct"
    else:
        recorded_source = source

    search_type = "not_a_search"
    if recorded_source == "google":
        search_type = "brand" if rng.random() < chance["brand_search"] else "generic"
        if rng.random() < broken["search_type_hidden"]:
            search_type = "unknown"

    pages = list(chance["landing"])
    page_chances = list(chance["landing"].values())
    landing_page = rng.choice(pages + ["homepage"], p=page_chances + [1 - sum(page_chances)])

    # A lost cookie makes a returning visitor look new and wipes their history.
    first_visit = rng.random() < chance["first_visit"] or rng.random() < broken["cookie_lost"]
    earlier_touches = return_visits = days_to_signup = 0
    if not first_visit:
        earlier_touches = rng.poisson(chance["earlier_touches"])
        return_visits = 1 + rng.poisson(1.5)
        days_to_signup = max(1, round(chance["typical_days"] * rng.lognormal(0, 0.8)))

    return {
        "recorded_source": recorded_source,
        "search_type": search_type,
        "landing_page": str(landing_page),
        "first_visit": bool(first_visit),
        "earlier_touches": int(earlier_touches),
        "days_to_signup": int(days_to_signup),
        "viewed_comparison": bool(rng.random() < chance["comparison"]),
        "review_site_visit": bool(rng.random() < chance["review_visit"]),
        "pages_viewed": int(1 + rng.negative_binomial(2, 0.25)),
        "return_visits": int(return_visits),
    }


def run_survey(source: str, cfg: dict, rng) -> tuple[dict, str]:
    """Draw one person's survey. Returns the answers and what they meant."""
    s = cfg["survey"]
    if rng.random() >= s["answer_rate"][source]:
        return {"survey_answer": "", "followup_answer": ""}, ""

    roll = rng.random()
    if roll < s["says_google"][source]:
        meaning = "google"
    elif roll < s["says_google"][source] + s["says_vague"]:
        meaning = "vague"
    else:
        meaning = source
    typed = str(rng.choice(TYPED[meaning]))

    # The form only sees the typed words, so it looks for "google" in them.
    followup = ""
    if "google" in typed.lower() and rng.random() >= s["followup_skipped"]:
        yes = s["followup_yes"]["ai" if source == "ai" else "everyone_else"]
        followup = "yes" if rng.random() < yes else "no"
    return {"survey_answer": typed, "followup_answer": followup}, meaning


def generate(level: str, cfg: dict, seed: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build one company history. Returns (signups, truth)."""
    seed = cfg["seed"] if seed is None else seed
    strength = cfg["strength"][level]
    # Separate random streams, so all three levels share the same sign-ups and
    # the same survey. Only the behavior changes between them.
    count_rng, clue_rng, survey_rng, order_rng = (
        np.random.default_rng([seed, stream]) for stream in range(4))

    start = date.fromisoformat(cfg["start_date"])
    rows = []
    for d in range(cfg["days"]):
        day = (start + timedelta(days=d)).isoformat()
        for source, average in cfg["signups_per_day"].items():
            for _ in range(count_rng.poisson(average)):
                clues = make_clues(source, strength, cfg, clue_rng)
                survey, meaning = run_survey(source, cfg, survey_rng)
                rows.append({"date": day, **clues, **survey,
                             "true_source": source, "answer_meaning": meaning})

    # Shuffle before numbering, so the ID says nothing about the source.
    table = pd.DataFrame(rows).iloc[order_rng.permutation(len(rows))]
    table = table.sort_values("date", kind="stable").reset_index(drop=True)
    table.insert(0, "signup_id", [f"s{i:05d}" for i in range(len(table))])

    hidden = ["true_source", "answer_meaning"]
    return table.drop(columns=hidden), table[["signup_id"] + hidden]


def generate_split(cfg: dict, skipper_strength: float, seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Version 5: AI buyers who skip the survey behave differently from those who
    answer. Answerers keep the strong clues. Skippers get `skipper_strength`,
    where 1 means the same as answerers and 0 means like everyone else.
    """
    signups, truth = generate("a", {**cfg, "strength": {"a": 1.0}}, seed)
    other, same_truth = generate("a", {**cfg, "strength": {"a": skipper_strength}}, seed)
    assert truth.equals(same_truth)  # same people, same answers, only clues differ
    clues = [c for c in signups if c not in ("signup_id", "date", "survey_answer", "followup_answer")]
    change = (truth["true_source"] == "ai") & (signups["survey_answer"] == "")
    signups.loc[change, clues] = other.loc[change, clues]
    return signups, truth


def add_combinations(signups: pd.DataFrame, truth: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Version 5: make AI buyers stand out by pairs of clues, not single clues.

    Start from the None level, where AI buyers copy everyone else. Then change
    which AI buyers have each clue, without changing how many do:
      comparison page   moved to AI buyers on their first visit
      review-site visit moved to AI buyers who landed on product or pricing
    """
    rng = np.random.default_rng([seed, 9])
    signups = signups.copy()
    ai = truth["true_source"] == "ai"
    for clue, partner in [("viewed_comparison", signups["first_visit"]),
                          ("review_site_visit", signups["landing_page"].isin(["product", "pricing"]))]:
        # Partner first, then random order within each group.
        order = np.lexsort((rng.random(ai.sum()), ~partner[ai]))
        has_clue = np.zeros(ai.sum(), dtype=bool)
        has_clue[order[:signups.loc[ai, clue].sum()]] = True
        signups.loc[ai, clue] = has_clue
    return signups


def main() -> None:
    cfg = load_config()
    for level in cfg["strength"]:
        signups, truth = generate(level, cfg)
        folder = DATA / level
        folder.mkdir(parents=True, exist_ok=True)
        signups.to_csv(folder / "signups.csv", index=False)
        truth.to_csv(folder / "truth.csv", index=False)
        print(f"{level}: {len(signups)} synthetic sign-ups saved to {folder}")


if __name__ == "__main__":
    main()
