"""Website clues for the demo shop's sales. SYNTHETIC DATA.

The demo account has no website behavior, so the hidden source model has
nothing to learn from. This invents it: search type, landing page, days to
purchase and so on, plus the survey's follow-up question ("Did an AI tool help
you find us?"), which appears only when someone answered "Google".

The chances come from hidden_source/shop.yaml, the same $180 shop as version 5.
Like the rest of the demo generator, this needs each sale's true source to
invent the data. It writes only what a real shop would see.

Nothing already in the account changes: the clues go in their own file, and they
come from their own random numbers. A day's clues never change once written.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml

SHOP = Path(__file__).resolve().parents[1] / "hidden_source" / "shop.yaml"
CAUSE_TO_SHOP = {"ai_agent": "ai", "google_search": "google", "meta": "meta",
                 "linkedin": "linkedin", "email": "email"}


def _one_visit(source: str, last_touch: str, touches: int, answer: str, shop: dict, rng) -> dict:
    chance, broken, survey = shop["clues"][source], shop["broken_tracking"], shop["survey"]

    search_type = "not_a_search"
    if last_touch == "google_search":
        search_type = "brand" if rng.random() < chance["brand_search"] else "generic"
        if rng.random() < broken["search_type_hidden"]:
            search_type = "unknown"

    pages = list(chance["landing"])
    page_chances = list(chance["landing"].values())
    landing_page = str(rng.choice(pages + ["homepage"], p=page_chances + [1 - sum(page_chances)]))

    # Someone with an earlier tracked click has been here before, so this can't be
    # their first visit. For everyone else, a lost cookie can make it look that way.
    looks_new = rng.random() < chance["first_visit"] or rng.random() < broken["cookie_lost"]
    first_visit = touches == 0 and looks_new
    return_visits = days = 0
    if not first_visit:
        return_visits = 1 + rng.poisson(1.5)
        days = max(1, round(chance["typical_days"] * rng.lognormal(0, 0.8)))

    followup = ""
    if "google" in answer.lower() and rng.random() >= survey["followup_skipped"]:
        yes = survey["followup_yes"]["ai" if source == "ai" else "everyone_else"]
        followup = "yes" if rng.random() < yes else "no"

    return {"search_type": search_type, "landing_page": landing_page, "first_visit": bool(first_visit),
            "days_to_purchase": int(days), "pages_viewed": int(1 + rng.negative_binomial(2, 0.25)),
            "return_visits": int(return_visits), "followup_answer": followup}


def write_visits(demo_cfg: dict, data_dir: Path) -> pd.DataFrame:
    """Write visits.csv, one row per sale in the account so far."""
    data_dir = Path(data_dir)
    shop = yaml.safe_load(SHOP.read_text())
    sales = pd.read_csv(data_dir / "conversions.csv", keep_default_na=False)
    truth = pd.read_csv(data_dir / "truth_conversions.csv")
    sales = sales.merge(truth[["conversion_id", "cause"]], on="conversion_id", validate="one_to_one")
    steps = pd.read_csv(data_dir / "journeys.csv").groupby("conversion_id").size()
    touches = (sales["conversion_id"].map(steps).fillna(0) - 1).clip(lower=0).astype(int)

    rows = []
    for day, today in sales.groupby("date", sort=True):
        # One set of random numbers per day, so later weeks can't change this one.
        rng = np.random.default_rng([demo_cfg["seed"], pd.Timestamp(day).toordinal(), 7])
        for sale in today.itertuples():
            rows.append({"conversion_id": sale.conversion_id, **_one_visit(
                CAUSE_TO_SHOP[sale.cause], sale.last_touch, touches[sale.Index],
                sale.self_reported, shop, rng)})
    visits = pd.DataFrame(rows)
    visits.to_csv(data_dir / "visits.csv", index=False)
    return visits
