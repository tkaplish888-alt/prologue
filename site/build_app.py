"""Build app/data.js, the one file of numbers the public web app reads.

    python site/build_app.py      (also refreshes site/dashboard.json)

The agent writes for marketers. This script turns its decisions into facts a
non-marketer can follow: what it changed, what each sale was costing, and what
happened the week after. Every number is worked out here from the saved data;
app/app.js only displays them.

The answer key (which source really started each sale) is used here to grade
past decisions for the reader. The agent never sees this file or its output.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "site"))

import export  # noqa: E402

OUT = ROOT / "app" / "data.js"
REPLAY = ROOT / "evals" / "replay"


def _log(shop: Path) -> list:
    path = shop / "state" / "agent_log.json"
    return json.loads(path.read_text()) if path.exists() else []


def which_shop() -> Path:
    """The page shows the replay (evals/replay.py), because the first six weeks ran
    without the model. If the live shop ever takes over the replay's history, its
    first week is the same week, and the page follows the live shop again."""
    new, live = _log(REPLAY), _log(ROOT)
    finished = (REPLAY / "first_time.json").exists()
    return REPLAY if finished and new[0]["ran_at"] != live[0]["ran_at"] else ROOT


SHOP = which_shop()
PAID = ["google_search", "meta", "email", "linkedin"]
SOURCES = PAID + ["ai_agent", "direct"]

# The eight practice shops, in plain words. A new one falls back to its own description.
PRACTICE = {
    "baseline_new_seed": "Same problems as this shop, different numbers",
    "subtler_cost_spike": "One ad slowly gets more expensive",
    "problems_swapped": "The trouble is in Google ads instead",
    "healthy_account": "Nothing is wrong, so do nothing",
    "dark_funnel_heavy": "Most new buyers come from AI assistants",
    "false_alarm_only": "A harmless one-week spike",
    "unseen_cost_spike_linkedin": "LinkedIn ads get twice as expensive",
    "unseen_email_goes_dark": "The newsletter stops bringing sales",
}
MISSED = {
    "spotted email's missing credit": "It didn't notice the newsletter deserved more credit.",
    "cut google_search (costs rose)": "It saw Google ads getting more expensive, but didn't cut them.",
}


def _csv(name: str) -> pd.DataFrame:
    df = pd.read_csv(SHOP / "data" / name, parse_dates=["date"])
    df["week"] = (df["date"] - df["date"].dt.weekday.map(lambda d: pd.Timedelta(days=d)))
    return df


def _cost(df: pd.DataFrame, sales: float) -> float | None:
    return round(float(df["spend"].sum()) / sales, 2) if sales else None


def why(daily: pd.DataFrame, ch: str, end: pd.Timestamp) -> dict:
    """What the agent could see: cost per sale in the last 3 weeks against the 5 before."""
    d = daily[(daily["channel"] == ch) & (daily["date"] <= end)].sort_values("date")
    dry = d[d["conversions"].cumsum() == d["conversions"].sum()]
    dry = dry[dry["conversions"] == 0]  # days since the last sale
    weeks = sorted(d["week"].unique())[-8:]
    recent, earlier = d[d["week"].isin(weeks[-3:])], d[d["week"].isin(weeks[:-3])]
    start = d[d["week"].isin(sorted(d["week"].unique())[:8])]
    return {"dry_days": len(dry), "dry_spend": round(float(dry["spend"].sum())),
            "cost_start": _cost(start, start["conversions"].sum()),
            "cost_before": _cost(earlier, earlier["conversions"].sum()),
            "cost_recent": _cost(recent, recent["conversions"].sum())}


def after(daily: pd.DataFrame, ch: str, end: pd.Timestamp) -> dict | None:
    """The 7 days before the decision against the 7 days after it."""
    week = pd.Timedelta(days=7)
    if daily["date"].max() < end + week:
        return None
    a = daily[(daily["date"] > end - week) & (daily["date"] <= end)]
    b = daily[(daily["date"] > end) & (daily["date"] <= end + week)]
    ca, cb = a[a["channel"] == ch], b[b["channel"] == ch]
    return {"cost": [_cost(ca, ca["conversions"].sum()), _cost(cb, cb["conversions"].sum())],
            "spend": [round(float(ca["spend"].sum())), round(float(cb["spend"].sum()))],
            "shop_sales": [int(a["conversions"].sum()), int(b["conversions"].sum())]}


def grade(daily: pd.DataFrame, truth: pd.DataFrame, move: dict, end: pd.Timestamp) -> dict:
    """Was the change right? Uses the answer key: did this source's real cost per sale rise?

    Compares the 3 weeks before the decision with the shop's first 8 weeks. A cut
    is right if each real sale cost at least 25% more, or there were none at all.
    """
    ch = move["channel"]
    d = daily[(daily["channel"] == ch) & (daily["date"] <= end)]
    t = truth[(truth["cause"] == ch) & (truth["date"] <= end)]
    weeks = sorted(d["week"].unique())
    def part(ws):
        x, n = d[d["week"].isin(ws)], int(t["week"].isin(ws).sum())
        return _cost(x, n), n / x["date"].nunique()
    (c0, s0), (c1, s1) = part(weeks[:8]), part(weeks[-3:])
    credit = lambda ws: round(7 * float(d[d["week"].isin(ws)]["conversions"].sum()) / d[d["week"].isin(ws)]["date"].nunique())
    recent14 = t[t["date"] > end - pd.Timedelta(days=14)]
    worse = recent14.empty or c1 is None or c1 >= 1.25 * c0
    cut = move["to"] < move["from"]
    return {"right": bool(worse == cut), "none": bool(recent14.empty),
            "real_cost": [c0, c1], "real_per_week": [round(7 * s0), round(7 * s1)],
            "credited_per_week": [credit(weeks[:8]), credit(weeks[-3:])]}


def credit_of_100(conv: pd.DataFrame, truth: pd.DataFrame, ch: str, end: pd.Timestamp) -> dict:
    """The source's credit out of 100 sales so far: by last click, by the most generous
    of the five attribution models the agent compares, and by the answer key."""
    conv = conv[conv["date"] <= end].drop(columns="week")
    credit = export.attribution.run_models(conv, pd.read_csv(SHOP / "data" / "journeys.csv"))
    share = 100 * (credit / credit.sum()).loc[ch]
    true = 100 * (truth.loc[truth["date"] <= end, "cause"] == ch).mean()
    return {"last_click": round(share["last_touch"]), "highest": round(share.max()), "true": round(true)}


def of_100_sales(conv: pd.DataFrame, truth: pd.DataFrame) -> list:
    """100 sales as [who got the credit, who really started it, how many], in true proportion."""
    j = conv.merge(truth[["conversion_id", "cause"]], on="conversion_id")
    n = j.groupby(["last_touch", "cause"]).size() / len(j) * 100
    whole = n.astype(int)
    for k in (n - whole).sort_values(ascending=False).index[: 100 - int(whole.sum())]:
        whole[k] += 1
    pairs = sorted(whole.items(), key=lambda kv: (SOURCES.index(kv[0][0]), SOURCES.index(kv[0][1])))
    return [[c, t, int(k)] for (c, t), k in pairs if k]


# The first time the agent read the estimate: the practice run on Dec 29, 2026, which saved nothing.
# https://github.com/tkaplish888-alt/spend-agent/actions/runs/52639918483
PRACTICE_RUN = {"practice": True, "end": "2026-12-12", "ai_share": 0.277, "part_of_google": 0.25,
                "google_return": 11.04, "cost_change": 1.10, "alarm": False, "google_moved": False}


def model_estimate(end: str) -> tuple[dict, dict]:
    """The model's estimate for this shop, and the numbers behind it.

    Uses the estimate the weekly run saved. If that is missing or older than the
    data, it runs the same model here on a copy, so nothing in the account changes.
    """
    from hidden_source.account import load_account, save_estimate
    from hidden_source.survey import count_answers, unclear_only
    from sources.demo_visits import write_visits

    demo = yaml.safe_load((ROOT / "config.yaml").read_text())["demo"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for name in ["conversions", "journeys", "daily", "truth_conversions"]:
            shutil.copy(SHOP / "data" / f"{name}.csv", tmp)
        write_visits(demo, tmp)  # invents the website clues; the model never opens the truth file
        saved = SHOP / "outputs" / "hidden_sources.json"
        est = json.loads(saved.read_text()) if saved.exists() else {}
        if est.get("period", [None, None])[1] != end:
            est = save_estimate(tmp, tmp / "estimate.json", demo["seed"])
        unclear = unclear_only(load_account(tmp))
    said_ai = count_answers(unclear)["with_followup"]
    known = unclear.loc[said_ai.index]
    of_100 = lambda clue: [round(100 * float(clue[said_ai == v].mean())) for v in (True, False)]
    return est, {"unclear": len(unclear), "answered": len(said_ai), "said_ai": int(said_ai.sum()),
                 "clues": [["Bought on their first visit", *of_100(known["first_visit"].astype(bool))],
                           ["Came straight to the site, with no search or ad", *of_100(known["recorded_source"] == "direct")]]}


def model_section(d: dict, daily: pd.DataFrame, truth: pd.DataFrame, dots: list) -> dict:
    est, behind = model_estimate(d["run"]["data_end"])
    if not est["reliable"]:
        return {"reliable": False, "reasons": est["reasons"], "use": PRACTICE_RUN, **behind}
    # Of the 100 dots, how many recorded as Google or unknown the model gives to AI.
    n = {c: sum(k for credit, _, k in dots if credit == c) for c in ("google_search", "direct")}
    use = PRACTICE_RUN
    if "estimate_hidden_sources" in _tools(d["run"]["run"]):
        cost = est["google_cost"]
        use = {"practice": False, "end": d["run"]["data_end"], "ai_share": est["ai_share"],
               "part_of_google": est["part_of_channel"]["google_search"],
               "google_return": _google_return(daily),
               "cost_change": cost.get("change"), "alarm": cost.get("rose_40_percent", False),
               "google_moved": any(m["channel"] == "google_search" for m in d["runs"][0]["moves"])}
    return {"reliable": True, "share": est["ai_share"], "range": est["range"], "survey": est["survey_share"],
            "people": round(est["ai_share"] * est["sales"]), "survey_people": round(est["survey_share"] * est["sales"]),
            "true_people": int((truth["cause"] == "ai_agent").sum()),
            "dots": {c: round(k * est["part_of_channel"].get(c, 0)) for c, k in n.items()}, "use": use, **behind}


def _google_return(daily: pd.DataFrame) -> float:
    """What Google ads brought back for each $1 in the last 7 days, by its own report."""
    g = daily[(daily["channel"] == "google_search") & (daily["date"] > daily["date"].max() - pd.Timedelta(days=7))]
    return round(float(g["revenue"].sum() / g["spend"].sum()), 2)


def week_story(run: int, end: pd.Timestamp, conv: pd.DataFrame, truth: pd.DataFrame, cfg: dict) -> dict:
    """What the clicks and the model said in one week, using only data up to that week."""
    from agent.tools import ToolBox
    from sources.base import SpendData

    upto = lambda df: df[df["date"] <= end]
    daily, conv, truth = upto(_csv("daily.csv")).drop(columns="week"), upto(conv), upto(truth)
    j = pd.read_csv(SHOP / "data" / "journeys.csv")
    data = SpendData(daily=daily, conversions=conv.drop(columns="week"), journeys=j[j["conversion_id"].isin(conv["conversion_id"])],
                     meta={"paid_channels": ["google_search", "meta", "linkedin", "email"], "untracked_channel": "direct"})
    trends = ToolBox(data, cfg, {}, []).get_trends()["channels"]
    clicks = {c: {"last": [t["cpa_change_by_model"]["last_touch"][k] for k in ("earlier", "last_3_weeks")],
                  "first": [t["cpa_change_by_model"]["first_touch"][k] for k in ("earlier", "last_3_weeks")],
                  "rise": t["cost_rise"]} for c, t in trends.items()}
    story = {"clicks": clicks, "of_100": of_100_sales(conv, truth), "model": None,
             "google_return": _google_return(daily),
             "true_ai": round(100 * float((truth["cause"] == "ai_agent").mean()))}
    saved = SHOP / "outputs" / "runs" / f"run_{run}" / "hidden_sources.json"
    if saved.exists():
        e = json.loads(saved.read_text())
        cost = e.get("google_cost", {})
        story["model"] = {"reliable": e["reliable"], "reasons": e.get("reasons", []),
                          "cost_change": cost.get("change"), "alarm": cost.get("rose_40_percent", False)}
        if e["reliable"]:
            n = {c: sum(k for credit, _, k in story["of_100"] if credit == c) for c in ("google_search", "direct")}
            story["model"].update(share=e["ai_share"], range=e["range"], part_of_google=e["part_of_channel"]["google_search"],
                                  dots={c: round(k * e["part_of_channel"].get(c, 0)) for c, k in n.items()})
    return story


def _tools(run: int) -> list:
    log = _log(SHOP)
    return next(e["tools_used"] for e in log if e["run"] == run)


def main() -> dict:
    d = export.main(SHOP, ROOT)
    daily, conv, truth = _csv("daily.csv"), _csv("conversions.csv"), _csv("truth_conversions.csv")

    weekly = []
    for wk, g in daily.groupby("week"):
        days = g["date"].nunique()
        by = g.groupby("channel")
        weekly.append({"week": str(wk.date()), "sales": round(g["conversions"].sum() / days, 1),
                       "spend": {c: round(float(by["spend"].sum().get(c, 0)) / days) for c in PAID}})

    first = pd.Timestamp(d["runs"][-1]["data_end"])
    def period(end):
        g = daily[(daily["date"] > end - pd.Timedelta(days=21)) & (daily["date"] <= end)]
        return {"spend": round(float(g["spend"].sum()) / 21), "sales": round(g["conversions"].sum() / 21, 1)}

    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    first_time = REPLAY / "first_time.json"
    before = {e["run"]: e["moves"] for e in json.loads(first_time.read_text())} if first_time.exists() else {}
    replayed = bool(before) and _log(REPLAY)[0]["ran_at"] == _log(SHOP)[0]["ran_at"]
    runs = []
    for r in reversed(d["runs"]):
        end = pd.Timestamp(r["data_end"])
        runs.append({"run": r["run"], "end": r["data_end"], "sure": r["confidence"], "steps": r["tool_calls"],
                     "used_model": "estimate_hidden_sources" in _tools(r["run"]),
                     "story": week_story(r["run"], end, conv, truth, cfg),
                     "first_time": before.get(r["run"]) if replayed else None,
                     # Changes it made the first time and not in the replay: was skipping them right?
                     "skipped": [{**m, "grade": grade(daily, truth, m, end)} for m in (before.get(r["run"], []) if replayed else [])
                                 if m["channel"] not in {x["channel"] for x in r["moves"]}],
                     "moves": [{"channel": m["channel"], "from": m["from"], "to": m["to"], "sure": m["confidence"],
                                "why": why(daily, m["channel"], end), "after": after(daily, m["channel"], end),
                                "grade": {**grade(daily, truth, m, end), "credit": credit_of_100(conv, truth, m["channel"], end)}} for m in r["moves"] if m["from"] != m["to"]]})

    last = daily["date"].max()
    recent = daily[daily["date"] > last - pd.Timedelta(days=21)].groupby("channel")[["spend", "conversions"]].sum()
    watched = {f["channel"] for f in d["flags"] if f["verdict"] == "watch"}
    ev = d["held_out_evals"]["v2"] or {"results": []}
    dots = of_100_sales(conv, truth)
    model = model_section(d, daily, truth, dots)
    model["answers_per_sale"] = round(model["answered"] / len(conv), 3)  # survey answers the model can learn from
    data = {
        "replayed": _log(REPLAY)[-1]["ran_at"][:10] if replayed else None,
        "start_run": d["runs"][-1]["data_end"],
        "updated": d["run"]["data_end"],
        "before": period(first), "now": period(last),
        "weekly": weekly, "runs": runs,
        "channels": [{"id": c, "start": d["budgets"]["starting"][c], "now": d["budgets"]["current"][c],
                      "cost": _cost(recent.loc[[c]], recent.loc[c, "conversions"]) if d["budgets"]["current"][c] else None,
                      "watched": c in watched} for c in PAID],
        "of_100": dots, "model": model,
        "what_if": [[s["agent_share"], round(100 * s["misallocated"]["last_touch"])] for s in d["dark_funnel_scenarios"]],
        "practice": [{"about": PRACTICE.get(x["scenario"], x["about"]), "passed": x["passed"],
                      "missed": " ".join(MISSED.get(c, c) for c in x["failed_checks"])} for x in ev["results"]],
        "software": json.loads((ROOT / "hidden_source" / "data" / "software_test.json").read_text()),
        "marketer": {
            "memo": d["memo_markdown"], "test": d["tests"],
            "steps": [t["label"] for t in d["trace"]],
            "models": d["model_names"], "credit": d["attribution"]["credit_share"],
            "truth": d["attribution"]["true_share"], "wrong": d["scorecard"]["attribution_misallocated_share"],
            "target": d["settings"]["min_roas_target"], "max_increase": d["settings"]["max_increase_per_run"],
        },
    }
    OUT.write_text("// Made by site/build_app.py. Don't edit by hand. All of it is synthetic.\nwindow.DATA = "
                   + json.dumps(data, separators=(",", ":")) + ";\n")
    return data


if __name__ == "__main__":
    main()
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")
