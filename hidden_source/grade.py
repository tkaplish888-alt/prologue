"""The only file allowed to open truth.csv. SYNTHETIC DATA.

Version 6 (add --account) checks the ad account's estimate on fresh $180 shops.
Version 5 (add --stress) finds where the corrected model stops being reliable.
Version 4 (add --correct) checks each correction to the model, one at a time.
Version 3 (add --model) checks how well the first model scores unseen sign-ups.
Version 2 (add --survey) checks how far off the survey counts are.
Version 1 uses it for two checks on the unclear sign-ups (recorded as Google or
direct), where AI can hide:
  1. How do AI buyers differ from everyone else at each level?
  2. Does any single column give the answer away?

Run: python -m hidden_source.grade            (version 1)
     python -m hidden_source.grade --survey   (version 2)
     python -m hidden_source.grade --model    (version 3)
     python -m hidden_source.grade --correct  (version 4)
     python -m hidden_source.grade --stress   (version 5, slow)
     python -m hidden_source.grade --warning  (version 5, the "below the survey" check)
     python -m hidden_source.grade --account  (version 6)
     python -m hidden_source.grade --cost     (version 6, does it spot Google's hidden cost rise?)
     python -m hidden_source.grade --skips    (version 6, the same when AI buyers skip the survey)
     python -m hidden_source.grade --typos    (version 6, how much unreadable AI answers move the estimate)
     python -m hidden_source.grade --sorter   (version 6, keyword rules against Claude. Needs an API key)
"""

from __future__ import annotations

import os
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import product

# The histories already run side by side, one per processor. Without this, each one
# also starts a thread per processor and they slow each other down.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .generate import DATA, add_combinations, generate, generate_split, load_config
from .survey import bootstrap_range, count_answers, sort_answer, unclear_only

CHECK_SEEDS = range(100, 120)  # 20 fresh company histories
SURVEY_SEEDS = range(200, 210)  # 10 more, for grading the survey
MODEL_SEEDS = range(300, 310)  # 10 more, for grading the model
STRESS_SEEDS = range(400, 420)  # 20 more, for the stress test
RULE_SEEDS = range(500, 510)  # 10 more, for checking when the tool should refuse
ACCOUNT_SEEDS = range(700, 720)  # 20 more, for the ad account
WARNING_SEEDS = range(600, 620)  # 20 more, for the "below the survey" warning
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


def grade_model(level: str, cfg: dict, seeds=MODEL_SEEDS) -> pd.DataFrame:
    """One row per fresh history: how well the model ranks people (AUC, where
    0.5 is a coin flip), and how far each estimate is from the true share."""
    # Loaded here because it needs scikit-learn, which the weekly run doesn't install.
    from .model import clue_columns, fit_and_estimate

    rows = []
    for seed in seeds:
        signups, truth = generate(level, cfg, seed)
        unclear = unclear_only(signups)
        result = fit_and_estimate(unclear, seed)  # the truth is never passed in
        is_ai = truth.set_index("signup_id")["true_source"] == "ai"

        def score(model, people):
            return pd.Series(model.predict_proba(clue_columns(people))[:, 1], index=people.index)

        def auc_on_truth(people):
            return auc(score(result.model, people), people["signup_id"].map(is_ai))

        def auc_on_answers(model, people):
            return auc(score(model, people), people["label"] == 1)

        true_share = unclear["signup_id"].map(is_ai).mean()
        survey_share = count_answers(unclear)["with_followup"].mean()
        rows.append({
            "seed": seed,
            "auc_train_answers": auc_on_answers(result.model, result.train),
            "auc_test_answers": auc_on_answers(result.model, result.test),
            "auc_test_truth": auc_on_truth(result.test),
            "auc_skipped_truth": auc_on_truth(result.skipped),
            "tree_auc_train_answers": auc_on_answers(result.tree, result.train),
            "tree_auc_test_answers": auc_on_answers(result.tree, result.test),
            "true": true_share * 100,
            "model": result.share * 100,
            "survey_with_followup": survey_share * 100,
            "model_closer": abs(result.share - true_share) < abs(survey_share - true_share),
        })
    return pd.DataFrame(rows).set_index("seed")


def model_main() -> None:
    cfg = load_config()
    print("SYNTHETIC DATA. The first model against the truth, unclear sign-ups only.")
    for level in cfg["strength"]:
        table = grade_model(level, cfg).astype(float)
        summary = pd.DataFrame({"average": table.mean(), "lowest": table.min(),
                                "highest": table.max()})
        print(f"\n=== {level.upper()}, {len(table)} fresh histories")
        print(summary.round(2).to_string())


def grade_corrections(level: str, cfg: dict, seeds=MODEL_SEEDS) -> pd.DataFrame:
    """One row per fresh history: the true AI share and each estimate of it, in
    percent. Same histories as version 3, so the estimates can be compared."""
    from .correct import corrected_share
    from .model import fit_and_estimate

    rows = []
    for seed in seeds:
        signups, truth = generate(level, cfg, seed)
        unclear = unclear_only(signups)
        relabeled = fit_and_estimate(unclear, seed, "with_followup")
        is_ai = truth.set_index("signup_id")["true_source"] == "ai"
        rows.append({
            "seed": seed,
            "true": unclear["signup_id"].map(is_ai).mean() * 100,
            "survey_with_followup": count_answers(unclear)["with_followup"].mean() * 100,
            "model_v3": fit_and_estimate(unclear, seed).share * 100,
            "model_followup": relabeled.share * 100,
            "model_followup_shift": corrected_share(relabeled) * 100,
        })
    return pd.DataFrame(rows).set_index("seed")


def grade_comparison(level: str, cfg: dict, seeds=MODEL_SEEDS) -> pd.DataFrame:
    """One row per fresh history: each model's average AUC over the five parts,
    scored on the survey labels, so a real company could run this too."""
    from .correct import compare_models

    rows = {seed: compare_models(unclear_only(generate(level, cfg, seed)[0]), seed).mean()
            for seed in seeds}
    return pd.DataFrame(rows).T.rename_axis("seed")


def grade_calibration(level: str, cfg: dict, seeds=MODEL_SEEDS) -> dict[str, pd.DataFrame]:
    """Do the probabilities match what happened? Averaged over fresh histories.
    `answered` is checked against survey labels, as a real company could. The two
    `skipped` tables are checked against the truth."""
    from .correct import calibration_table, held_back_probabilities, skipper_probabilities
    from .model import fit_and_estimate

    tables = {"answered": [], "skipped_before": [], "skipped_after": []}
    for seed in seeds:
        signups, truth = generate(level, cfg, seed)
        unclear = unclear_only(signups)
        result = fit_and_estimate(unclear, seed, "with_followup")
        is_ai = truth.set_index("signup_id")["true_source"] == "ai"
        started_with_ai = result.skipped["signup_id"].map(is_ai)
        before, after = skipper_probabilities(result)
        tables["answered"].append(calibration_table(*held_back_probabilities(unclear, seed)))
        tables["skipped_before"].append(calibration_table(before, started_with_ai))
        tables["skipped_after"].append(calibration_table(after, started_with_ai))
    return {name: sum(runs) / len(runs) for name, runs in tables.items()}


def correct_main() -> None:
    cfg = load_config()
    print("SYNTHETIC DATA. Each correction against the truth, unclear sign-ups only.")
    for level in cfg["strength"]:
        table = grade_corrections(level, cfg)
        miss = table.sub(table["true"], axis=0).abs()
        summary = pd.DataFrame({"average": table.mean(), "lowest": table.min(),
                                "highest": table.max(), "average_miss": miss.mean()})
        print(f"\n=== {level.upper()}, {len(table)} fresh histories")
        print(summary.round(1).to_string())
        scores = grade_comparison(level, cfg)
        wins = (scores["logistic_regression"] > scores["gradient_boosting"]).sum()
        print("\nAUC on held-back answers, 0.5 = coin flip (average of five parts):")
        print(scores.mean().round(3).to_string())
        print(f"Logistic regression scored higher in {wins} of {len(scores)} histories")
        print("\nWhat the model said against what happened, in percent, lowest group first:")
        for name, table in grade_calibration(level, cfg).items():
            print(f"{name}:\n{table.round(1).to_string()}")


def grade_stress_seed(seed: int, strengths, answers, missing) -> list[dict]:
    """One company history, made harder in every combination asked for. One row
    each: the true AI share, the estimates and the range, in percent."""
    from .stress import estimates, hide_visits, keep_answers, stress_config

    rows = []
    for strength in strengths:
        signups, truth = generate("stress", stress_config(load_config(), strength), seed)
        unclear = unclear_only(signups)
        is_ai = truth.set_index("signup_id")["true_source"] == "ai"
        true_share = unclear["signup_id"].map(is_ai).mean()
        for how_many, share in product(answers, missing):
            # The same random picks at every strength, so only the clues differ.
            rng = np.random.default_rng([seed, how_many, round(share * 100)])
            harder = hide_visits(keep_answers(unclear, how_many, rng), share, rng)
            result = estimates(harder, seed)  # the truth is never passed in
            rows.append({"seed": seed, "strength": strength, "answers": how_many,
                         "missing": share, "signups": len(unclear), "true": true_share * 100,
                         **{name: value * 100 for name, value in result.items()}})
    return rows


def grade_stress(strengths, answers, missing, seeds=STRESS_SEEDS) -> pd.DataFrame:
    """Every combination on every history, sharing the work across processors."""
    with ProcessPoolExecutor() as pool:
        jobs = [pool.submit(grade_stress_seed, seed, strengths, answers, missing)
                for seed in seeds]
        table = pd.DataFrame([row for job in jobs for row in job.result()])
    table["model_miss"] = (table["model"] - table["true"]).abs()
    table["survey_miss"] = (table["survey"] - table["true"]).abs()
    table["model_closer"] = table["model_miss"] < table["survey_miss"]
    table["truth_in_range"] = table["true"].between(table["low"], table["high"])
    table["range_width"] = table["high"] - table["low"]
    return table


def grade_split_seed(seed: int, skipper_strengths, ai_answer_rate=None) -> list[dict]:
    """One company history. AI buyers who skip act less and less like AI buyers
    who answer, which breaks the assumption behind the skipping adjustment.
    `ai_answer_rate` changes how often AI buyers answer (normally 0.20, against
    about 0.40 for everyone else)."""
    from .stress import estimates

    cfg = load_config()
    if ai_answer_rate is not None:
        cfg["survey"]["answer_rate"]["ai"] = ai_answer_rate
    rows = []
    for strength in skipper_strengths:
        signups, truth = generate_split(cfg, strength, seed)
        unclear = unclear_only(signups)
        is_ai = truth.set_index("signup_id")["true_source"] == "ai"
        result = estimates(unclear, seed)  # the truth is never passed in
        rows.append({"seed": seed, "skipper_strength": strength, "signups": len(unclear),
                     "answers": int((unclear["survey_answer"] != "").sum()),
                     "true": unclear["signup_id"].map(is_ai).mean() * 100,
                     **{name: value * 100 for name, value in result.items()}})
    return rows


def grade_companies_seed(seed: int) -> list[dict]:
    """Train on each company, test on each company. One row per pair."""
    from .correct import corrected_share
    from .model import clue_columns, fit_and_estimate
    from .stress import company_config, mark_unknown_clues, transfer_share

    people, trained, is_ai = {}, {}, {}
    for name in ("b2b", "shop"):
        signups, truth = generate("stress", company_config(name), seed)
        people[name] = unclear_only(mark_unknown_clues(name, signups))
        trained[name] = fit_and_estimate(people[name], seed, "with_followup")
        is_ai[name] = people[name]["signup_id"].map(
            truth.set_index("signup_id")["true_source"] == "ai")

    rows = []
    for train, test in product(people, people):
        same = train == test
        skipped = people[test]["survey_answer"] == ""
        p = trained[train].model.predict_proba(clue_columns(people[test]))[:, 1]
        rows.append({
            "seed": seed, "train": train, "test": test, "signups": len(people[test]),
            "true": is_ai[test].mean() * 100,
            "survey": count_answers(people[test])["with_followup"].mean() * 100,
            "model": 100 * (corrected_share(trained[test]) if same
                            else transfer_share(trained[train], people[test])),
            # Ranking, on people who skipped, so no model has seen their answer.
            "auc": auc(pd.Series(p)[skipped], is_ai[test][skipped]),
        })
    return rows


def grade_models_seed(seed: int, answers) -> list[dict]:
    """Logistic regression against gradient boosting, on the usual strong clues
    and on clues that only work in pairs. `auc` is ranking on people who skipped,
    and `share` is the total. Both are graded against the truth."""
    from .correct import new_gradient_boosting, share_from
    from .model import clue_columns, new_logistic_regression
    from .stress import keep_answers, stress_config

    rows = []
    for data in ("usual", "combinations"):
        strength = 1.0 if data == "usual" else 0.0
        cfg = stress_config(load_config(), strength)
        # 90 days gives about 2,000 answers. Asking for more needs more days.
        cfg["days"] *= max(1, -(-max(answers) // 2000))
        signups, truth = generate("stress", cfg, seed)
        if data == "combinations":
            signups = add_combinations(signups, truth, seed)
        everyone = unclear_only(signups)
        is_ai = everyone["signup_id"].map(truth.set_index("signup_id")["true_source"] == "ai")
        for how_many in answers:
            unclear = keep_answers(everyone, how_many, np.random.default_rng([seed, how_many]))
            skipped = unclear["survey_answer"] == ""
            for name, model in [("logistic", new_logistic_regression()),
                                ("boosting", new_gradient_boosting(seed))]:
                share = share_from(model, unclear)
                p = pd.Series(model.predict_proba(clue_columns(unclear[skipped]))[:, 1],
                              index=unclear.index[skipped])
                rows.append({"seed": seed, "data": data, "answers": how_many, "model": name,
                             "signups": len(unclear), "true": is_ai.mean() * 100,
                             "share": share * 100, "auc": auc(p, is_ai[skipped]),
                             "survey": count_answers(unclear)["with_followup"].mean() * 100})
    return rows


def on_every_seed(grade_one, *args, seeds=STRESS_SEEDS) -> pd.DataFrame:
    """Run one of the tests above on 20 histories."""
    with ProcessPoolExecutor() as pool:
        jobs = [pool.submit(grade_one, seed, *args) for seed in seeds]
        table = pd.DataFrame([row for job in jobs for row in job.result()])
    estimate = "share" if "share" in table else "model"
    table[f"{estimate}_miss"] = (table[estimate] - table["true"]).abs()
    table["survey_miss"] = (table["survey"] - table["true"]).abs()
    return table


def reasons_for(row) -> list[str]:
    """The rule's reasons for one graded estimate. The table holds percentages."""
    from .stress import reasons_not_to_answer

    return reasons_not_to_answer(row.answers, row.low / 100, row.high / 100,
                                 row.survey / 100, row.model / 100)


def grade_rule(table: pd.DataFrame) -> pd.Series:
    """How often "I can't answer" is right. A bad estimate is off by more than
    10 points, about 500 people out of 5,100."""
    refused = pd.Series([bool(reasons_for(row)) for row in table.itertuples()], index=table.index)
    bad = table["model_miss"] > 10
    return pd.Series({"estimates": len(table), "bad": bad.sum(),
                      "bad_blocked": (bad & refused).sum(), "usable": (~bad).sum(),
                      "usable_blocked": (~bad & refused).sum()})


def grade_warning(table: pd.DataFrame) -> pd.Series:
    """What the "below the survey" check adds to the other two. On a bad estimate
    it's a catch, on a usable one a false alarm."""
    from .stress import BELOW_SURVEY

    reasons = pd.Series([reasons_for(row) for row in table.itertuples()], index=table.index)
    passes_the_others = reasons.map(lambda r: not set(r) - {BELOW_SURVEY})
    shown = table[passes_the_others]
    warned = reasons[passes_the_others].map(lambda r: BELOW_SURVEY in r).astype(bool)
    bad = shown["model_miss"] > 10
    return pd.Series({"estimates": len(table), "shown": len(shown), "bad": bad.sum(),
                      "bad_warned": (bad & warned).sum(), "usable": (~bad).sum(),
                      "usable_warned": (~bad & warned).sum()})


def warning_main() -> None:
    """The warning on companies not used to choose the rule or the warning."""
    from .stress import ANSWERS, STRENGTHS

    print("SYNTHETIC DATA. Does \"below the survey\" catch what the rule misses?")
    for name, rate in [("AI buyers answer half as often (normal)", None),
                       ("AI buyers answer twice as often as others", 0.80)]:
        table = on_every_seed(grade_split_seed, [1.0, 0.5, 0.0], rate, seeds=WARNING_SEEDS)
        print(f"\n=== {name}, by how much AI buyers who skip act like those who answer")
        results = {s: grade_warning(rows) for s, rows in table.groupby("skipper_strength")}
        print(pd.DataFrame(results).T.to_string())
        print(table.groupby("skipper_strength")[["true", "survey", "model"]].mean().round(1).to_string())
    print("\n=== Every clue strength and number of answers")
    print(grade_warning(grade_stress(STRENGTHS, ANSWERS, [0.0], WARNING_SEEDS)).to_string())


def grade_account_seed(seed: int, changes: dict | None = None, name: str = "fresh shops") -> dict:
    """Build one demo ad account, estimate it as the weekly run would, and compare.
    Shares are percentages of ALL the shop's sales. `changes` is an eval scenario."""
    import tempfile
    from pathlib import Path

    import yaml

    from evals.suite import _merge
    from sources.demo_generator import generate_history
    from sources.demo_visits import write_visits

    from .account import estimate_account, load_account

    demo = yaml.safe_load((Path(__file__).parents[1] / "config.yaml").read_text())["demo"]
    demo = _merge({**demo, "seed": seed}, changes or {})
    with tempfile.TemporaryDirectory() as folder:
        generate_history(demo, Path(folder))
        write_visits(demo, Path(folder))
        e = estimate_account(load_account(folder), demo["seed"], repeats=100)
        truth = pd.read_csv(Path(folder) / "truth_conversions.csv")
    low, high = e.get("range", (np.nan, np.nan))
    return {"account": name, "seed": demo["seed"], "answers": e["survey_answers"],
            "true": (truth["cause"] == "ai_agent").mean() * 100,
            "survey": e.get("survey_share", np.nan) * 100, "model": e.get("ai_share", np.nan) * 100,
            "low": low * 100, "high": high * 100, "reliable": e["reliable"], "reasons": "; ".join(e["reasons"])}


NO_PROBLEMS = {name: {"enabled": False} for name in ("meta_cpa_doubles", "linkedin_no_results", "google_promo_spike")}


def _google_problem(efficiency: float) -> dict:
    return {**NO_PROBLEMS, "meta_cpa_doubles": {"enabled": True, "channel": "google_search",
                                                "efficiency": efficiency, "from_day": 60}}


# Google's real cost per sale goes up by 1 / efficiency from day 60 of 90.
COST_CASES = {
    "Google's real cost doubles": {"planted": _google_problem(0.5)},
    "Google's real cost rises 54%": {"planted": _google_problem(0.65)},
    "healthy, AI grows from 5% to 40%": {"planted": NO_PROBLEMS},
    "healthy, AI grows from 20% to 60%": {"planted": NO_PROBLEMS, "dark_funnel": {"agent_share_start": 0.2, "agent_share_end": 0.6}},
    "healthy, AI steady at 25%": {"planted": NO_PROBLEMS, "dark_funnel": {"agent_share_start": 0.25, "agent_share_end": 0.25}},
    "healthy, almost no AI": {"planted": NO_PROBLEMS, "dark_funnel": {"agent_share_start": 0.02, "agent_share_end": 0.05}},
    "Google fine, Meta and LinkedIn in trouble": {},
}
SKIP_SEEDS = range(1040, 1080)  # 40 more. 960 to 999 were used to choose, 1000 to 1039 for the first check
# Tonishqa's rule for choosing an alarm: "clearly" different means more than this many
# points of the sales recorded as Google or direct. Chosen on shops 960 to 999.
CLEARLY = 6
COST_SEEDS = range(920, 960)  # 40 more. Seeds 900 to 919 were used while building it


def grade_cost_seed(case: str, seed: int, ai_skips: bool = False) -> dict:
    """Does the before-and-now comparison spot Google's real cost rise?

    With `ai_skips`, 4 of 10 people answer the survey, but only 2 of 10 AI buyers,
    as at the B2B company. Half of the AI buyers' answers are erased at random."""
    import tempfile
    from pathlib import Path

    import yaml

    from evals.suite import _merge
    from sources.demo_generator import generate_history
    from sources.demo_visits import write_visits

    from .account import google_cost_change, load_account
    from .correct import corrected_share
    from .model import fit_and_estimate

    demo = yaml.safe_load((Path(__file__).parents[1] / "config.yaml").read_text())["demo"]
    demo = _merge({**demo, "seed": seed}, COST_CASES[case])
    if ai_skips:
        demo["self_report"] = {"response_rate": 0.40}
    with tempfile.TemporaryDirectory() as folder:
        generate_history(demo, Path(folder))
        if ai_skips:
            path = Path(folder) / "conversions.csv"
            sales = pd.read_csv(path)
            truth = pd.read_csv(Path(folder) / "truth_conversions.csv")
            erase = (truth["cause"] == "ai_agent") & (np.random.default_rng([seed, 5]).random(len(sales)) < 0.5)
            sales.loc[erase, "self_reported"] = None
            sales.to_csv(path, index=False)
        write_visits(demo, Path(folder))
        daily = pd.read_csv(Path(folder) / "daily.csv")
        sales = load_account(folder)
        c = google_cost_change(sales, daily, seed)
        # Both overall AI shares, for Tonishqa's rule for choosing between alarms.
        unclear = unclear_only(sales)
        survey_share = count_answers(unclear)["with_followup"].mean()
        model_share = corrected_share(fit_and_estimate(unclear, seed, "with_followup"))
    google = daily[daily["channel"] == "google_search"].groupby("date")[["spend", "conversions"]].sum()
    week = pd.to_datetime(google.index) - pd.to_timedelta(pd.to_datetime(google.index).weekday, unit="D")
    recent = week >= sorted(week.unique())[-3]
    cost = lambda rows: rows["spend"].sum() / rows["conversions"].sum()
    return {"case": case, "seed": seed, "reported": cost(google[recent]) / cost(google[~recent]),
            "survey_share": survey_share, "model_share": model_share, **c}


def skips_main() -> None:
    """The same alarm four ways, when AI buyers answer less often than others."""
    print("SYNTHETIC DATA. The 40% alarm on Google's real cost. 40 new shops per case.")
    for ai_skips, label in ((False, "AI buyers answer as often as others"),
                            (True, "2 of 10 AI buyers answer, 4 of 10 others")):
        jobs = [(case, seed, ai_skips) for case in COST_CASES for seed in SKIP_SEEDS]
        with ProcessPoolExecutor() as pool:
            table = pd.DataFrame(list(pool.map(grade_cost_seed, *zip(*jobs), chunksize=8)))
        table["model alone"] = table["change"] >= 1.4
        table["survey alone"] = table["change_using_survey_only"] >= 1.4
        table["both agree"] = table["model alone"] & table["survey alone"]
        # Tonishqa's rule. Shares close: use the survey. Model clearly higher: AI buyers
        # are skipping, so use the model. Model clearly lower: no answer.
        gap = (table["model_share"] - table["survey_share"]) * 100
        table["choosing rule"] = np.where(gap > CLEARLY, table["model alone"], table["survey alone"]) & (gap >= -CLEARLY)
        table["rule used model"] = gap > CLEARLY
        table["rule: no answer"] = gap < -CLEARLY
        table["couldn't compare"] = ~table["can_compare"].astype(bool)
        print(f"\n=== {label}\n" + table.groupby("case", sort=False)[
            ["model alone", "survey alone", "both agree", "choosing rule", "rule used model",
             "rule: no answer", "couldn't compare"]].sum().astype(int).to_string())


def cost_main() -> None:
    print("SYNTHETIC DATA. Google's cost per sale, last 3 weeks against before. 40 new shops per case.")
    jobs = [(case, seed) for case in COST_CASES for seed in COST_SEEDS]
    with ProcessPoolExecutor() as pool:
        table = pd.DataFrame(list(pool.map(grade_cost_seed, *zip(*jobs), chunksize=8)))
    table["alarm_reported"] = table["reported"] >= 1.4
    table["alarm_ai_left_in"] = table["change_with_ai_left_in"] >= 1.4
    table["alarm"] = table["change"] >= 1.4
    table["alarm_survey_only"] = table["change_using_survey_only"] >= 1.4
    by_case = table.groupby("case", sort=False)
    print("\nAverage change (1.00 = no change)")
    print(by_case[["reported", "change_with_ai_left_in", "change", "change_using_survey_only"]].mean().round(2).to_string())
    print("\nHow many of 40 shops raise the 40% alarm")
    print(by_case[["can_compare", "alarm_reported", "alarm_ai_left_in", "alarm", "alarm_survey_only"]].sum().to_string())


def account_main() -> None:
    from evals.suite import SCENARIOS

    print("SYNTHETIC DATA. The ad account's estimate, as a percentage of all its sales.")
    with ProcessPoolExecutor() as pool:
        fresh = [pool.submit(grade_account_seed, seed) for seed in ACCOUNT_SEEDS]
        evals = [pool.submit(grade_account_seed, 0, s["demo"], name) for name, s in SCENARIOS.items()]
        fresh, evals = (pd.DataFrame([job.result() for job in jobs]) for jobs in (fresh, evals))
    miss = pd.DataFrame({name: (fresh[name] - fresh["true"]).abs() for name in ("survey", "model")})
    print("\n=== 20 fresh shops")
    print(fresh.drop(columns=["account", "reasons"]).round(1).to_string(index=False))
    print(f"Typical miss: survey {miss['survey'].mean():.1f} points, model {miss['model'].mean():.1f}. "
          f"Model closer in {(miss['model'] < miss['survey']).sum()} of {len(fresh)}. "
          f"Answered in {fresh['reliable'].sum()} of {len(fresh)}.")
    print("Reasons for not answering:", fresh.loc[~fresh["reliable"], "reasons"].value_counts().to_dict())
    print("\n=== The held-out scenarios the agent is tested on")
    print(evals.drop(columns="seed").round(1).to_string(index=False))


def grade_sorter(client, typed: pd.DataFrame, repeats: int = 3) -> tuple[pd.DataFrame, dict]:
    """Keyword rules against Claude on the same answers. Claude sorts them several
    times, because it can answer differently. Vague answers should stay unsorted.
    `typed` has the words and what they meant; only the words go to Claude."""
    from .sorter import sort_with_claude

    table = typed.assign(right=typed["meaning"].replace("vague", "unsorted"),
                         rules=typed["typed"].map(sort_answer))
    tokens = {"input": 0, "output": 0}
    for n in range(1, repeats + 1):
        table[f"claude_{n}"], used = sort_with_claude(client, list(typed["typed"]))
        tokens = {k: tokens[k] + used[k] for k in tokens}
    return table, tokens


def grade_typos_seed(seed: int, shares) -> list[dict]:
    """How many typed AI answers can the sorting miss before the estimate moves?
    Every AI answer is made readable first, then a share of them unreadable."""
    from .correct import corrected_share
    from .model import fit_and_estimate

    signups, truth = generate("strong", load_config(), seed)
    unclear = unclear_only(signups)
    truth = truth.set_index("signup_id").loc[unclear["signup_id"]].set_index(unclear.index)
    means_ai = truth["answer_meaning"] == "ai"
    luck = pd.Series(np.random.default_rng([seed, 11]).random(len(unclear)), index=unclear.index)
    rows = []
    for share in shares:
        changed = unclear.copy()
        changed.loc[means_ai, "survey_answer"] = "ChatGPT"
        changed.loc[means_ai & (luck < share), "survey_answer"] = "zzz"
        estimate = corrected_share(fit_and_estimate(changed, seed, "with_followup"))
        rows.append({"seed": seed, "missed_share": share, "signups": len(unclear), "ai_answers": means_ai.sum(),
                     "missed": (means_ai & (luck < share)).sum(), "model": estimate * len(unclear),
                     "true": (truth["true_source"] == "ai").sum(),
                     "survey": count_answers(changed)["with_followup"].mean() * len(unclear)})
    return rows


def typos_main() -> None:
    table = on_every_seed(grade_typos_seed, [0, 0.05, 0.1, 0.2, 0.3, 0.5])
    print("SYNTHETIC DATA. The B2B company, strong clues, 20 histories. Counts of people.")
    print(table.groupby("missed_share")[["signups", "ai_answers", "missed", "model", "survey", "true"]].mean().round(0).astype(int).to_string())


def sorter_main() -> None:
    import json

    import anthropic

    from .generate import TYPED
    from .sorter import MODEL

    fresh = pd.read_csv(DATA / "typed" / "answers.csv", keep_default_na=False).merge(
        pd.read_csv(DATA / "typed" / "truth.csv"), on="answer_id", validate="one_to_one")
    known = pd.DataFrame([{"typed": t, "meaning": m} for m, texts in TYPED.items() for t in texts])
    client = anthropic.Anthropic(max_retries=5)
    print("SYNTHETIC DATA. Typed answers sorted into the right source.")
    report = {"label": "synthetic data", "model": MODEL}
    for name, typed in [("answers the rules were written around", known), ("new answers", fresh)]:
        table, tokens = grade_sorter(client, typed)
        sorters = [c for c in table if c == "rules" or c.startswith("claude_")]
        right = {s: int((table[s] == table["right"]).sum()) for s in sorters}
        # The two mistakes that move the AI estimate.
        is_ai = table["right"] == "ai"
        missed = {s: int((is_ai & (table[s] != "ai")).sum()) for s in sorters}
        false_ai = {s: int((~is_ai & (table[s] == "ai")).sum()) for s in sorters}
        print(f"\n=== {name}: {len(table)} answers, {is_ai.sum()} mean AI. Tokens: {tokens}")
        print(pd.DataFrame({"sorted right": right, "AI missed": missed, "wrongly AI": false_ai}).to_string())
        wrong = table[(table[sorters].ne(table["right"], axis=0)).any(axis=1)]
        print(wrong[["typed", "right", *sorters]].to_string(index=False))
        report[name] = {"answers": len(table), "right": right, "ai_missed": missed,
                        "wrongly_ai": false_ai, "tokens": tokens,
                        "table": table[["typed", "right", *sorters]].to_dict("records")}
    (DATA / "typed" / "results.json").write_text(json.dumps(report, indent=1))


def stress_main() -> None:
    from .stress import ANSWERS, MISSING, STRENGTHS

    print("SYNTHETIC DATA. The corrected model under stress, 20 fresh histories each.")
    print("All numbers are percentages of the unclear sign-ups. The full grid takes a while.")

    print("\n=== AI buyers who skip act less and less like those who answer")
    split = on_every_seed(grade_split_seed, [1.0, 0.5, 0.25, 0.0])
    print(split.groupby("skipper_strength").mean().drop(columns=["seed", "signups"]).round(1).to_string())

    print("\n=== Train on one company, test on another")
    pairs = on_every_seed(grade_companies_seed).groupby(["test", "train"])
    print(pairs[["true", "survey", "model", "model_miss"]].mean().round(1).to_string())
    print(pairs["model"].agg(["min", "max"]).round(1).to_string())

    print("\n=== Logistic regression against gradient boosting")
    models = pd.concat([on_every_seed(grade_models_seed, ANSWERS), on_every_seed(grade_models_seed, [8000])])
    print(models.pivot_table(index=["data", "answers"], columns="model",
                             values=["auc", "share_miss"]).round(2).to_string())

    print("\n=== Every combination of clue strength, answers and missing visits")
    table = grade_stress(STRENGTHS, ANSWERS, MISSING)
    summary = table.groupby(["missing", "answers", "strength"])[
        ["model_miss", "survey_miss", "model_closer", "truth_in_range", "range_width"]].mean()
    print(summary.round(2).to_string())

    print("\n=== Does \"I can't answer\" block the bad estimates? On 10 histories not used to choose it")
    print(grade_rule(grade_stress(STRENGTHS, ANSWERS, [0.0], RULE_SEEDS)).to_string())


def software_main() -> None:
    """Save the software company's results for the web app's "Model test" page."""
    import json

    from .stress import STRENGTHS

    def people(table: pd.DataFrame, column: str) -> pd.Series:
        return (table[column] * table["signups"] / 100).round().astype(int)

    split = on_every_seed(grade_split_seed, [1.0, 0.0])
    usual, blend_in = (split[split["skipper_strength"] == s] for s in (1.0, 0.0))
    names = ["true", "survey", "model"]
    grid = grade_stress(STRENGTHS, [500, 2000], [0.0])
    for name in ("model", "survey"):
        grid[f"{name}_people"] = grid[f"{name}_miss"] * grid["signups"] / 100
    model = grid.groupby(["answers", "strength"])["model_people"].mean().round().astype(int)
    report = {
        "note": "SYNTHETIC. 20 made-up software companies. Counts of people. "
                "Made by: python -m hidden_source.grade --software",
        "signups": int(usual["signups"].mean().round()),
        "answers": int(usual["answers"].mean().round()),
        "companies": [dict(zip(names, map(int, row))) for row in
                      zip(*(people(usual, name) for name in names))],
        "blend_in": {name: int(people(blend_in, name).mean().round()) for name in names},
        "blend_in_below_survey": int((blend_in["model"] < blend_in["survey"]).sum()),
        "strengths": STRENGTHS,
        "miss": {"survey": grid.groupby("strength")["survey_people"].mean().round().astype(int).tolist(),
                 "500": model[500].tolist(), "2000": model[2000].tolist()},
    }
    (DATA / "software_test.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report))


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
    if "--software" in sys.argv:
        software_main()
    elif "--typos" in sys.argv:
        typos_main()
    elif "--skips" in sys.argv:
        skips_main()
    elif "--cost" in sys.argv:
        cost_main()
    elif "--sorter" in sys.argv:
        sorter_main()
    elif "--account" in sys.argv:
        account_main()
    elif "--warning" in sys.argv:
        warning_main()
    elif "--stress" in sys.argv:
        stress_main()
    elif "--correct" in sys.argv:
        correct_main()
    elif "--model" in sys.argv:
        model_main()
    elif "--survey" in sys.argv:
        survey_main()
    else:
        main()
