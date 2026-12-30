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
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "site"))

import export  # noqa: E402

OUT = ROOT / "app" / "data.js"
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
    df = pd.read_csv(ROOT / "data" / name, parse_dates=["date"])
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
        return _cost(x, n), round(n / x["date"].nunique(), 1)
    (c0, s0), (c1, s1) = part(weeks[:8]), part(weeks[-3:])
    recent14 = t[t["date"] > end - pd.Timedelta(days=14)]
    worse = recent14.empty or c1 is None or c1 >= 1.25 * c0
    cut = move["to"] < move["from"]
    return {"right": bool(worse == cut), "none": bool(recent14.empty),
            "real_cost": [c0, c1], "real_per_day": [s0, s1]}


def of_100_sales(conv: pd.DataFrame, truth: pd.DataFrame) -> list:
    """100 sales as [who got the credit, who really started it, how many], in true proportion."""
    j = conv.merge(truth[["conversion_id", "cause"]], on="conversion_id")
    n = j.groupby(["last_touch", "cause"]).size() / len(j) * 100
    whole = n.astype(int)
    for k in (n - whole).sort_values(ascending=False).index[: 100 - int(whole.sum())]:
        whole[k] += 1
    pairs = sorted(whole.items(), key=lambda kv: (SOURCES.index(kv[0][0]), SOURCES.index(kv[0][1])))
    return [[c, t, int(k)] for (c, t), k in pairs if k]


def main() -> dict:
    d = export.main(ROOT)
    daily, conv, truth = _csv("daily.csv"), _csv("conversions.csv"), _csv("truth_conversions.csv")

    weekly = []
    for wk, g in daily.groupby("week"):
        days = g["date"].nunique()
        by = g.groupby("channel")
        weekly.append({"week": str(wk.date()), "sales": round(g["conversions"].sum() / days, 1),
                       "spend": {c: round(float(by["spend"].sum().get(c, 0)) / days) for c in PAID}})

    first = pd.Timestamp(d["moves_history"][0]["data_end"])
    def period(end):
        g = daily[(daily["date"] > end - pd.Timedelta(days=21)) & (daily["date"] <= end)]
        return {"spend": round(float(g["spend"].sum()) / 21), "sales": round(g["conversions"].sum() / 21, 1)}

    runs = []
    for r in reversed(d["runs"]):
        end = pd.Timestamp(r["data_end"])
        runs.append({"run": r["run"], "end": r["data_end"], "sure": r["confidence"], "steps": r["tool_calls"],
                     "moves": [{"channel": m["channel"], "from": m["from"], "to": m["to"], "sure": m["confidence"],
                                "why": why(daily, m["channel"], end), "after": after(daily, m["channel"], end),
                                "grade": grade(daily, truth, m, end)} for m in r["moves"]]})

    last = daily["date"].max()
    recent = daily[daily["date"] > last - pd.Timedelta(days=21)].groupby("channel")[["spend", "conversions"]].sum()
    watched = {f["channel"] for f in d["flags"] if f["verdict"] == "watch"}
    ev = d["held_out_evals"]["v2"] or {"results": []}
    data = {
        "start_run": d["moves_history"][0]["data_end"],
        "updated": d["run"]["data_end"],
        "before": period(first), "now": period(last),
        "weekly": weekly, "runs": runs,
        "channels": [{"id": c, "start": d["budgets"]["starting"][c], "now": d["budgets"]["current"][c],
                      "cost": _cost(recent.loc[[c]], recent.loc[c, "conversions"]) if d["budgets"]["current"][c] else None,
                      "watched": c in watched} for c in PAID],
        "of_100": of_100_sales(conv, truth),
        "what_if": [[s["agent_share"], round(100 * s["misallocated"]["last_touch"])] for s in d["dark_funnel_scenarios"]],
        "practice": [{"about": PRACTICE.get(x["scenario"], x["about"]), "passed": x["passed"],
                      "missed": " ".join(MISSED.get(c, c) for c in x["failed_checks"])} for x in ev["results"]],
        "marketer": {
            "memo": d["memo_markdown"], "test": d["tests"],
            "steps": [t["label"] for t in d["trace"]],
            "models": d["model_names"], "credit": d["attribution"]["credit_share"],
            "truth": d["attribution"]["true_share"], "wrong": d["scorecard"]["attribution_misallocated_share"],
            "target": d["settings"]["min_roas_target"],
        },
    }
    OUT.write_text("// Made by site/build_app.py. Don't edit by hand. All of it is synthetic.\nwindow.DATA = "
                   + json.dumps(data, separators=(",", ":")) + ";\n")
    return data


if __name__ == "__main__":
    main()
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")
