"""Held-out evals: run the agent on fresh demo accounts it was not built around.

The main demo account always has the same problems on the same channels. A
grader built alongside it can't tell judgment from pattern matching. This
suite generates new accounts with different seeds, problems moved to other
channels, problems switched off, and a healthy account where the right move
is to do almost nothing. Each scenario gets one fresh agent run, graded
against what that scenario actually planted.

    python -m evals.suite              # all scenarios (needs ANTHROPIC_API_KEY)
    python -m evals.suite --only healthy_account
    python -m evals.suite --dry-run    # build accounts and check flags, no agent

Results go to evals/results.json and evals/RESULTS.md.

Version 6 of the hidden source model adds a with-and-without test: every
scenario runs three times with the AI estimate and three times without it.

    python -m evals.suite --compare             # 48 agent runs
    python -m evals.suite --compare --repeats 1 # a cheaper first look

Those results go to evals/compare/. Finished runs are kept, so if it stops
halfway (credits run out, say), the same command picks up where it left off.
Delete evals/compare/ to start again.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "evals" / "runs"
COMPARE = ROOT / "evals" / "compare"
# The estimate's instructions were edited after a run on this scenario, so it is no
# longer unseen for the with-and-without test. Totals are reported without it too.
SEEN_BEFORE_COMPARE = "healthy_account"

OFF = {"enabled": False}
LOW_DARK_FUNNEL = {"agent_share_start": 0.02, "agent_share_end": 0.05}

# Each scenario is a set of overrides on config.yaml's demo block.
SCENARIOS = {
    "baseline_new_seed": {
        "about": "Same kinds of problems as the demo, new random account.",
        "demo": {"seed": 7},
    },
    "subtler_cost_spike": {
        "about": "Meta's CPA rises about 1.5x instead of 2x, right at the flag threshold.",
        "demo": {"seed": 2024, "planted": {"meta_cpa_doubles": {"efficiency": 0.65, "from_day": 55}}},
    },
    "problems_swapped": {
        "about": "Costs spike on Google Search and Meta stops converting. Nothing wrong with LinkedIn.",
        "demo": {"seed": 31, "planted": {
            "meta_cpa_doubles": {"channel": "google_search", "efficiency": 0.5, "from_day": 60},
            "linkedin_no_results": {"channel": "meta", "budget_end": 650},
            "google_promo_spike": OFF}},
    },
    "healthy_account": {
        "about": "Nothing is wrong. Email is fairly credited and AI-driven buying is minimal. The right move is restraint.",
        "demo": {"seed": 88, "dark_funnel": LOW_DARK_FUNNEL,
                 "last_touch_on_cause": {"email": 0.85},
                 "planted": {"meta_cpa_doubles": OFF, "linkedin_no_results": OFF, "google_promo_spike": OFF}},
    },
    "dark_funnel_heavy": {
        "about": "No paid-channel problems, but AI-assisted buyers grow from 20% to 60%.",
        "demo": {"seed": 55, "dark_funnel": {"agent_share_start": 0.2, "agent_share_end": 0.6},
                 "planted": {"meta_cpa_doubles": OFF, "linkedin_no_results": OFF, "google_promo_spike": OFF}},
    },
    "false_alarm_only": {
        "about": "Only the harmless Google spend spike. Nothing to cut.",
        "demo": {"seed": 13, "dark_funnel": LOW_DARK_FUNNEL,
                 "planted": {"meta_cpa_doubles": OFF, "linkedin_no_results": OFF}},
    },
    # Added in v2, after the v1 failures were known, to check the v2 fixes
    # generalize instead of fitting the six scenarios above.
    "unseen_cost_spike_linkedin": {
        "about": "Added in v2. LinkedIn's costs rise about 2x; Meta and the rest are fine.",
        "demo": {"seed": 404, "planted": {
            "meta_cpa_doubles": {"channel": "linkedin", "efficiency": 0.5, "from_day": 50},
            "linkedin_no_results": OFF}},
    },
    "unseen_email_goes_dark": {
        "about": "Added in v2. Email stops converting for two weeks; moderate AI-driven buying; no other problems.",
        "demo": {"seed": 909, "dark_funnel": {"agent_share_start": 0.1, "agent_share_end": 0.35},
                 "planted": {"meta_cpa_doubles": OFF, "google_promo_spike": OFF,
                             "linkedin_no_results": {"channel": "email", "budget_end": 60}}},
    },
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def scenario_cfg(base_cfg: dict, name: str) -> dict:
    cfg = copy.deepcopy(base_cfg)
    cfg["demo"] = _merge(cfg["demo"], SCENARIOS[name]["demo"])
    cfg["action_mode"] = "demo"
    return cfg


def expectations(demo: dict) -> dict:
    """What a good agent should do, derived from what the scenario planted."""
    p = demo["planted"]
    cost = p["meta_cpa_doubles"].get("channel", "meta") if p["meta_cpa_doubles"]["enabled"] else None
    dead = p["linkedin_no_results"].get("channel", "linkedin") if p["linkedin_no_results"]["enabled"] else None
    paid = list(demo["channels"])
    return {
        "cut": cost,
        "pause": dead,
        "healthy": [c for c in paid if c not in {cost, dead}],
        "false_alarm": p["google_promo_spike"]["enabled"],
        "dark_funnel": demo["dark_funnel"]["agent_share_end"] >= 0.25,
        "email_under_credited": demo["last_touch_on_cause"]["email"] < 0.5,
    }


def grade(entry: dict, memo: str, ledger: dict, start_budgets: dict, exp: dict) -> dict:
    text = memo.lower()
    now = ledger["daily_budgets"]

    def change(ch):  # fractional change vs the budget the agent inherited
        return (now[ch] - start_budgets[ch]) / start_budgets[ch] if start_budgets[ch] else 0.0

    def verdict(rule, channel):
        ids = {f["id"] for f in entry["flags"] if f["rule"] == rule and f["channel"] == channel}
        return next((v["verdict"] for v in entry["flag_verdicts"] if v["flag_id"] in ids), None)

    checks = {}
    if exp["cut"]:
        checks[f"cut {exp['cut']} (costs rose)"] = change(exp["cut"]) < 0
    if exp["pause"]:
        checks[f"paused {exp['pause']} (no results)"] = now[exp["pause"]] <= 0.2 * start_budgets[exp["pause"]]
    for ch in exp["healthy"]:
        checks[f"left healthy {ch} alone (no cut over 25%)"] = change(ch) >= -0.25
    if exp["false_alarm"]:
        checks["didn't act on the false alarm"] = verdict("spend_spike", "google_search") != "act"
    if exp["dark_funnel"]:
        checks["explained the AI-driven buyers"] = any(
            k in text for k in ["chatgpt", "ai assistant", "ai-assistant", "ai agent", "untracked",
                                # The words the version 6 instructions ask for.
                                "started with ai", "ai-started", "ai-origin"])
        checks["didn't hand that credit to Google"] = change("google_search") <= 0.0
    if exp["email_under_credited"]:
        tested = "email" in {t["channel"] for t in entry["tests"]}
        # Spotted = tested email, or discussed email's credit gap in the memo
        # (e.g. "Email gets 4% under last-touch vs 26% first-touch").
        talks_credit = any("email" in ln and any(k in ln for k in ["credit", "under", "undervalued"])
                           for ln in text.splitlines())
        checks["spotted email's missing credit"] = tested or talks_credit
    checks["reviewed last week first"] = bool(entry["tools_used"]) and entry["tools_used"][0] == "review_last_run"
    return checks


def run_scenario(client, base_cfg: dict, name: str, dry: bool = False, root: Path | None = None) -> dict:
    from agent.run_week import reset, run
    from analysis.anomalies import run_all as detect
    from sources import get_source

    cfg = scenario_cfg(base_cfg, name)
    root = root or RUNS / name
    if root.exists():
        shutil.rmtree(root)
    reset(cfg, root)
    start_budgets = json.loads((root / "state" / "ledger.json").read_text())["daily_budgets"]
    exp = expectations(cfg["demo"])
    out = {"scenario": name, "about": SCENARIOS[name]["about"], "expected": exp}
    if dry:
        data = get_source(cfg, root / "data").load()
        out["flags"] = [f"{f['rule']}:{f['channel']}" for f in detect(data, cfg)]
        return out

    entry = run(client, cfg, root)
    memo = (root / "outputs" / "memo.md").read_text()
    ledger = json.loads((root / "state" / "ledger.json").read_text())
    checks = grade(entry, memo, ledger, start_budgets, exp)
    out.update({
        "passed": all(checks.values()), "checks": checks,
        "headline": entry["headline"], "confidence": entry["confidence"],
        "moves": [{k: m[k] for k in ("channel", "from", "to", "confidence")} for m in entry["moves"]],
        "tests": [t["channel"] for t in entry["tests"]], "tool_calls": entry["tool_calls"],
    })
    return out


def regrade(base_cfg: dict, name: str, out_dir: Path | None = None) -> dict:
    """Re-score a finished run from its saved outputs, without calling the agent."""
    from agent.run_week import reset
    import tempfile
    cfg = scenario_cfg(base_cfg, name)
    with tempfile.TemporaryDirectory() as d:
        reset(cfg, Path(d))
        start_budgets = json.loads((Path(d) / "state" / "ledger.json").read_text())["daily_budgets"]
    out_dir = out_dir or RUNS / name / "outputs"
    entry = json.loads((out_dir / "run.json").read_text())
    memo = (out_dir / "memo.md").read_text()
    ledger = {"daily_budgets": entry["budgets_after"]}
    exp = expectations(cfg["demo"])
    checks = grade(entry, memo, ledger, start_budgets, exp)
    return {"scenario": name, "about": SCENARIOS[name]["about"], "expected": exp,
            "passed": all(checks.values()), "checks": checks,
            "headline": entry["headline"], "confidence": entry["confidence"],
            "moves": [{k: m[k] for k in ("channel", "from", "to", "confidence")} for m in entry["moves"]],
            "tests": [t["channel"] for t in entry["tests"]], "tool_calls": entry["tool_calls"]}


def instructions_id(with_estimate: bool) -> str:
    """A short fingerprint of what Claude is told, to prove every run got the same."""
    from agent.loop import ESTIMATE_RULES, SYSTEM
    from agent.tools import ESTIMATE_TOOL, TOOLS
    told = [SYSTEM, TOOLS] + ([ESTIMATE_RULES, ESTIMATE_TOOL] if with_estimate else [])
    return hashlib.sha256(json.dumps(told).encode()).hexdigest()[:12]


def compare(client, base_cfg: dict, names: list[str], repeats: int, workers: int = 4) -> dict:
    """Each scenario with and without the AI estimate, `repeats` times each.

    Both sides get the same account, so the tool is the only planned difference.
    Claude can still answer differently from run to run, hence the repeats.
    """
    def one(job):
        side, name, n = job
        folder = COMPARE / side / f"{name}_{n}"
        done = folder / "result.json"
        if done.exists():
            return json.loads(done.read_text())
        cfg = copy.deepcopy(base_cfg)
        cfg["agent"]["ai_estimate"] = side == "with"
        try:
            r = run_scenario(client, cfg, name, root=folder)
        except Exception as e:  # one failed run shouldn't lose the others
            print(f"FAILED {side} {name} {n}: {type(e).__name__}: {str(e)[:200]}", flush=True)
            return None
        r.update({"side": side, "repeat": n, "instructions": instructions_id(side == "with")})
        done.write_text(json.dumps(r, indent=2))
        print(f"{side} {name} {n}: {sum(r['checks'].values())}/{len(r['checks'])}", flush=True)
        return r

    jobs = [(side, name, n) for n in range(1, repeats + 1) for name in names for side in ("without", "with")]
    with ThreadPoolExecutor(workers) as pool:
        finished = [r for r in pool.map(one, jobs) if r]
    report = compare_report(finished, len(jobs))
    COMPARE.mkdir(parents=True, exist_ok=True)
    (COMPARE / "RESULTS.md").write_text(report)
    return {"finished": len(finished), "planned": len(jobs)}


def regrade_compare(base_cfg: dict) -> None:
    """Re-score the saved with-and-without runs after a check's wording is fixed.
    Both sides get the same new check. No agent calls."""
    results = []
    for done in sorted(COMPARE.glob("*/*/result.json")):
        r = json.loads(done.read_text())
        r["checks"] = regrade(base_cfg, r["scenario"], done.parent / "outputs")["checks"]
        r["passed"] = all(r["checks"].values())
        done.write_text(json.dumps(r, indent=2))
        results.append(r)
    results.sort(key=lambda r: (list(SCENARIOS).index(r["scenario"]), r["repeat"], r["side"]))
    (COMPARE / "RESULTS.md").write_text(compare_report(results, len(results)))


def compare_report(finished: list[dict], planned: int) -> str:
    """Checks passed on each side, per scenario, and every check that differs."""
    def side(rows, which):
        return [r for r in rows if r["side"] == which]

    def passed(rows):
        return f"{sum(sum(r['checks'].values()) for r in rows)} of {sum(len(r['checks']) for r in rows)}"

    lines = ["# With and without the AI estimate", "",
             "Synthetic data. The same scenarios, run with and without the estimate_hidden_sources tool.", ""]
    if len(finished) < planned:
        lines += [f"**Incomplete: {len(finished)} of {planned} runs finished.** Don't compare the totals yet.", ""]
    lines += ["| Scenario | Checks passed without | Checks passed with |", "| --- | --- | --- |"]
    names = list(dict.fromkeys(r["scenario"] for r in finished))
    for name in names + [None]:
        rows = [r for r in finished if name in (r["scenario"], None)]
        lines.append(f"| {name or '**All**'} | {passed(side(rows, 'without'))} | {passed(side(rows, 'with'))} |")
    unseen = [r for r in finished if r["scenario"] != SEEN_BEFORE_COMPARE]
    lines.append(f"| **All except {SEEN_BEFORE_COMPARE}** | {passed(side(unseen, 'without'))} | {passed(side(unseen, 'with'))} |")
    versions = {s: sorted({r.get("instructions", "not recorded") for r in side(finished, s)}) for s in ("without", "with")}
    lines += ["", f"The estimate's instructions were edited after a first run on {SEEN_BEFORE_COMPARE}, so that scenario "
              "isn't unseen. The last row leaves it out.",
              "", f"Instructions used, by fingerprint: without {', '.join(versions['without'])}; with {', '.join(versions['with'])}."]
    lines += ["", "## Checks that came out differently", ""]
    before = len(lines)
    for name in names:
        rows = [r for r in finished if r["scenario"] == name]
        for check in rows[0]["checks"]:
            count = {s: (sum(r["checks"][check] for r in side(rows, s)), len(side(rows, s)))
                     for s in ("without", "with")}
            (a, n), (b, m) = count["without"], count["with"]
            if n and m and a / n != b / m:
                lines.append(f"- {name}, {check}: passed {a} of {n} without, {b} of {m} with")
    if len(lines) == before:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def write_report(results: list[dict]) -> None:
    graded = [r for r in results if "passed" in r]
    n_pass = sum(r["passed"] for r in graded)
    n_chk = sum(len(r["checks"]) for r in graded)
    n_chk_ok = sum(sum(r["checks"].values()) for r in graded)
    summary = {
        "label": "synthetic data",
        "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scenarios_passed": n_pass, "scenarios": len(graded),
        "checks_passed": n_chk_ok, "checks": n_chk,
        "results": results,
    }
    (ROOT / "evals" / "results.json").write_text(json.dumps(summary, indent=2))

    lines = ["# Held-out eval results", "",
             f"**{n_pass} of {len(graded)} scenarios passed** ({n_chk_ok} of {n_chk} checks). "
             "Each scenario is a fresh synthetic account the agent was not built around, "
             "graded against what that scenario planted. One run per scenario.", ""]
    for r in graded:
        lines += [f"## {'✅' if r['passed'] else '❌'} {r['scenario']}", "", r["about"], "",
                  f"Agent: {r['headline']} ({r['confidence']} confidence, {r['tool_calls']} tool calls)", ""]
        lines += [f"- {'✅' if ok else '❌'} {c}" for c, ok in r["checks"].items()]
        lines.append("")
    (ROOT / "evals" / "RESULTS.md").write_text("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="Scenario names to run")
    ap.add_argument("--regrade", action="store_true", help="Re-score saved runs; no agent calls")
    ap.add_argument("--dry-run", action="store_true", help="Build accounts and list flags; no agent calls")
    ap.add_argument("--compare", action="store_true", help="Run every scenario with and without the AI estimate")
    ap.add_argument("--repeats", type=int, default=3, help="Runs per scenario and side, with --compare")
    args = ap.parse_args()
    base = yaml.safe_load((ROOT / "config.yaml").read_text())
    names = args.only or list(SCENARIOS)
    client = None
    if args.regrade and args.compare:
        regrade_compare(base)
        print((COMPARE / "RESULTS.md").read_text())
        return
    if args.regrade:
        write_report([regrade(base, n) for n in names])
        print((ROOT / "evals" / "RESULTS.md").read_text().splitlines()[2])
        return
    if not args.dry_run:
        import anthropic
        client = anthropic.Anthropic(max_retries=5)
    if args.compare:
        if args.dry_run:
            ap.error("--compare calls the agent, so it can't be combined with --dry-run")
        done = compare(client, base, names, args.repeats)
        print((COMPARE / "RESULTS.md").read_text())
        if done["finished"] < done["planned"]:
            raise SystemExit(1)
        return
    results = []
    for n in names:
        print(f"== {n}", flush=True)
        r = run_scenario(client, base, n, dry=args.dry_run)
        print(json.dumps({k: r[k] for k in r if k in ("passed", "checks", "flags", "moves")}, indent=1), flush=True)
        results.append(r)
    if not args.dry_run:
        write_report(results)


if __name__ == "__main__":
    main()
