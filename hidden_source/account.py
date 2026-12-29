"""Version 6: the estimate for the ad account. SYNTHETIC DATA.

Runs before the agent wakes up. It trains the version 4 model on the shop's own
sales, applies version 5's "I can't answer" rule, and saves one small JSON file.
The agent's tool only reads that file, so the maths happens here and not inside
Claude.

No access to the truth: only what a real shop would have.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .correct import corrected_range, shift_to_fit, skipper_probabilities
from .model import clue_columns, fit_and_estimate
from .stress import MIN_ANSWERS, reasons_not_to_answer
from .survey import bootstrap_range, count_answers, unclear_only

RECORDED_AS = {"google_search": "google", "direct": "direct"}

# Google's cost, now against before (Tonishqa's idea: split the estimate by period).
NOW_WEEKS = 3        # "now" is the last 3 weeks, the same as the agent's own cost rule
ALL_WEEKS = 13       # "before" is the rest of the last 13 weeks
COST_RISE = 1.4      # the agent's existing rule: a cost rise of about 40%
MIN_GOOGLE_ANSWERS = 50  # survey answers needed from Google buyers in the last 3 weeks


def load_account(data_dir: Path) -> pd.DataFrame:
    """The shop's sales in the layout versions 1 to 5 use."""
    data_dir = Path(data_dir)
    sales = pd.read_csv(data_dir / "conversions.csv", keep_default_na=False)
    visits = pd.read_csv(data_dir / "visits.csv", keep_default_na=False)
    steps = pd.read_csv(data_dir / "journeys.csv").groupby("conversion_id").size()
    table = sales.merge(visits, on="conversion_id", validate="one_to_one")
    return pd.DataFrame({
        "signup_id": table["conversion_id"],
        "date": table["date"],
        "recorded_source": table["last_touch"].replace(RECORDED_AS),
        "search_type": table["search_type"],
        "landing_page": table["landing_page"],
        "first_visit": table["first_visit"],
        # Tracked clicks before the last one.
        "earlier_touches": (table["conversion_id"].map(steps).fillna(0) - 1).clip(lower=0),
        "days_to_signup": table["days_to_purchase"],
        "viewed_comparison": np.nan,  # the shop has no comparison pages
        "review_site_visit": np.nan,  # and doesn't track review-site visits
        "pages_viewed": table["pages_viewed"],
        "return_visits": table["return_visits"],
        "survey_answer": table["self_reported"],
        "followup_answer": table["followup_answer"],
    })


def estimate_account(sales: pd.DataFrame, seed: int, repeats: int = 200) -> dict:
    """One estimate for the whole account. Shares run from 0 to 1.

    The model only looks at sales recorded as Google or direct, where AI hides.
    `ai_share` and `range` are then turned into shares of ALL sales, because
    that's what a budget decision needs.
    """
    unclear = unclear_only(sales)
    answers = count_answers(unclear)["with_followup"]
    result = {"label": "synthetic data", "period": [sales["date"].min(), sales["date"].max()],
              "sales": len(sales), "survey_answers": len(answers), "reliable": False}
    if answers.sum() < 5:
        return {**result, "reasons": [f"only {answers.sum()} survey answers name AI"]}

    fitted = fit_and_estimate(unclear, seed, "with_followup")
    _, skipped = skipper_probabilities(fitted)
    # Each unclear sale's chance of having started with AI: 0 or 1 for people who
    # answered, the model's adjusted probability for people who skipped.
    chance = pd.concat([answers.astype(float), pd.Series(skipped, index=fitted.skipped.index)])
    low, high = corrected_range(unclear, seed, repeats)
    reasons = reasons_not_to_answer(len(answers), low, high, answers.mean(), chance.mean())

    of_all = len(unclear) / len(sales)
    by_channel = chance.groupby(unclear["recorded_source"].replace({"google": "google_search"}))
    return {
        **result,
        "reliable": not reasons,
        "reasons": reasons,
        "ai_share": round(chance.mean() * of_all, 3),
        "range": [round(low * of_all, 3), round(high * of_all, 3)],
        "survey_share": round(answers.mean() * of_all, 3),
        # Where the AI sales were recorded. Adds up to 1.
        "taken_from": (by_channel.sum() / chance.sum()).round(2).to_dict(),
        # How much of each channel's recorded sales that is.
        "part_of_channel": by_channel.mean().round(2).to_dict(),
    }


def _week(dates) -> pd.Series:
    days = pd.to_datetime(dates)
    return days - pd.to_timedelta(days.dt.weekday, unit="D")


def google_cost_change(sales: pd.DataFrame, daily: pd.DataFrame, seed: int, survey_only: bool = False) -> dict:
    """What each real Google sale cost in the last 3 weeks, against the weeks before.

    One average can't show a recent change. So the model still learns from every
    answer, but each 3-week block of people who skipped gets its own adjustment,
    and the chances are added up separately for "before" and "now".

    A Google sale counts here if no other channel's click came first, minus its
    chance of having started with AI. That leaves out people like Ana, who came
    from the newsletter and then searched on Google.

    The same sum with survey answers alone is reported next to it, but doesn't
    decide. At first both had to agree. That threw away the model's advantage in
    shops where AI buyers skip the survey more than others.

    `survey_only` is the rival in the budget test: the same alarm without the model.
    """
    unclear = unclear_only(sales)
    answers = count_answers(unclear)["with_followup"]
    if answers.sum() < 5:
        return {"can_compare": False, "reason": "too few survey answers name AI"}
    google = daily[daily["channel"] == "google_search"]
    google = google.assign(week=_week(google["date"]))
    weeks = sorted(google["week"].unique())[-ALL_WEEKS:]
    position = _week(unclear["date"]).map({w: i for i, w in enumerate(reversed(weeks))})
    unclear, position = unclear[position.notna()], position.dropna()
    block = position // NOW_WEEKS
    skipped = unclear["survey_answer"] == ""
    alone = (unclear["recorded_source"] == "google") & (unclear["earlier_touches"] == 0)
    recent_answers = int((alone & ~skipped & (block == 0)).sum())
    if recent_answers < MIN_GOOGLE_ANSWERS or block.nunique() < 2:
        return {"can_compare": False, "reason": "too few recent survey answers from Google buyers"}

    fitted = fit_and_estimate(unclear_only(sales), seed, "with_followup")
    learned_share = fitted.train["label"].mean()
    p = pd.Series(fitted.model.predict_proba(clue_columns(fitted.skipped))[:, 1], index=fitted.skipped.index)
    by_model = answers.astype(float).reindex(unclear.index)
    by_survey = pd.Series(0.0, index=unclear.index)
    for b in block.unique():
        people = skipped & (block == b)
        if people.any():
            by_model[people] = shift_to_fit(p[unclear.index[people]].to_numpy(), learned_share)
        people = alone & (block == b)
        if (people & ~skipped).any():
            by_survey[people] = answers.reindex(unclear.index[people & ~skipped]).mean()

    def cost(is_now: bool, ai_chance: pd.Series) -> float:
        people = alone & ((block == 0) == is_now)
        spend = google.loc[google["week"].isin(weeks[-NOW_WEEKS:] if is_now else weeks[:-NOW_WEEKS]), "spend"].sum()
        return float(spend / (1 - ai_chance[people]).sum())

    # Looked up when called, so `used` below decides whose chances these are.
    def ai_part(is_now: bool) -> float:
        return round(float(used[alone & ((block == 0) == is_now)].mean()), 2)

    used = by_survey if survey_only else by_model
    nobody = pd.Series(0.0, index=unclear.index)
    model, survey, uncorrected = (cost(True, x) / cost(False, x) for x in (by_model, by_survey, nobody))
    return {
        "can_compare": True,
        "recent_google_answers": recent_answers,
        "before": {"from": str(weeks[0].date()), "ai_part": ai_part(False), "cost_per_sale": round(cost(False, used), 2)},
        "now": {"from": str(weeks[-NOW_WEEKS].date()), "ai_part": ai_part(True), "cost_per_sale": round(cost(True, used), 2)},
        "change": round(survey if survey_only else model, 2),
        "change_using_survey_only": round(survey, 2),
        "change_with_ai_left_in": round(uncorrected, 2),
        "rose_40_percent": bool((survey if survey_only else model) >= COST_RISE),
    }


def survey_estimate(sales: pd.DataFrame, seed: int) -> dict:
    """The rival in the budget test: the survey with its follow-up, and no model.
    It assumes people who skipped have the same mix as people who answered."""
    unclear = unclear_only(sales)
    answers = count_answers(unclear)["with_followup"]
    low, high = bootstrap_range(answers, np.random.default_rng(seed))
    of_all = len(unclear) / len(sales)
    source = unclear["recorded_source"].replace({"google": "google_search"})
    part = answers.groupby(source[answers.index]).mean()
    total = part * source.value_counts()
    enough = len(answers) >= MIN_ANSWERS
    return {"label": "synthetic data", "method": "survey only",
            "period": [sales["date"].min(), sales["date"].max()],
            "sales": len(sales), "survey_answers": len(answers), "reliable": enough,
            "reasons": [] if enough else [f"only {len(answers)} survey answers, and it needs {MIN_ANSWERS}"],
            "ai_share": round(answers.mean() * of_all, 3), "range": [round(low * of_all, 3), round(high * of_all, 3)],
            "survey_share": round(answers.mean() * of_all, 3),
            "taken_from": (total / total.sum()).round(2).to_dict(), "part_of_channel": part.round(2).to_dict()}


def save_estimate(data_dir: Path, out_file: Path, seed: int, survey_only: bool = False) -> dict:
    """The weekly step: read the shop's files, estimate, save."""
    if (Path(data_dir) / "visits.csv").exists():
        sales = load_account(data_dir)
        result = survey_estimate(sales, seed) if survey_only else estimate_account(sales, seed)
        result["google_cost"] = google_cost_change(sales, pd.read_csv(Path(data_dir) / "daily.csv"),
                                                   seed, survey_only)
    else:
        result = {"reliable": False, "reasons": ["there is no website behavior data for this account"]}
    Path(out_file).write_text(json.dumps(result, indent=2))
    return result
