"""Version 6: the estimate reaches the agent, and only when it should.

    python -m pytest tests/test_hidden_source_account.py
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml

pytest.importorskip("sklearn")

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from agent import run_week  # noqa: E402
from agent.loop import ESTIMATE_RULES  # noqa: E402
from agent.tools import ToolBox  # noqa: E402
from evals import suite  # noqa: E402
from hidden_source.account import estimate_account, load_account, save_estimate  # noqa: E402
from sources import DemoSource  # noqa: E402
from sources.demo_generator import advance_week, generate_history  # noqa: E402
from sources.demo_visits import write_visits  # noqa: E402
from test_week2 import PLAN, ScriptedClaude  # noqa: E402


@pytest.fixture(scope="module")
def cfg():
    return yaml.safe_load((ROOT / "config.yaml").read_text())


@pytest.fixture(scope="module")
def account(cfg, tmp_path_factory):
    folder = tmp_path_factory.mktemp("account")
    generate_history(cfg["demo"], folder)
    write_visits(cfg["demo"], folder)
    return folder


@pytest.fixture(scope="module")
def estimate(account):
    return estimate_account(load_account(account), seed=42, repeats=20)


def test_clues_never_contain_the_true_source(account):
    visits = pd.read_csv(account / "visits.csv", keep_default_na=False)
    assert "cause" not in visits and "ai_agent" not in set(visits.astype(str).to_numpy().ravel())
    assert "cause" not in load_account(account)


def test_clues_agree_with_the_rest_of_the_account(account):
    table = load_account(account)
    assert not (table["first_visit"] & (table["earlier_touches"] > 0)).any()
    assert (table.loc[table["recorded_source"] != "google", "search_type"] == "not_a_search").all()
    asked = table["followup_answer"] != ""
    assert (table.loc[asked, "survey_answer"] == "Google").all()


def test_new_weeks_leave_old_clues_alone(cfg, account, tmp_path):
    generate_history(cfg["demo"], tmp_path)
    advance_week(cfg["demo"], {ch: c["budget"] for ch, c in cfg["demo"]["channels"].items()}, tmp_path, week=1)
    longer = write_visits(cfg["demo"], tmp_path)
    before = pd.read_csv(account / "visits.csv", keep_default_na=False)
    assert len(longer) > len(before)
    pd.testing.assert_frame_equal(longer.head(len(before)), before, check_dtype=False)


def test_estimate_adds_up(estimate):
    low, high = estimate["range"]
    assert 0 <= low <= high <= 1
    assert sum(estimate["taken_from"].values()) == pytest.approx(1, abs=0.02)
    assert set(estimate["taken_from"]) == {"google_search", "direct"}
    assert estimate["reliable"] == (estimate["reasons"] == [])


def test_no_clues_means_no_answer(tmp_path):
    e = save_estimate(tmp_path, tmp_path / "e.json", seed=1)
    assert e["reliable"] is False and e["reasons"]


def test_tool_holds_back_an_unreliable_number(cfg, account, estimate):
    data = DemoSource(cfg, account).load()
    ledger = {"daily_budgets": {}}
    bad = {**estimate, "reliable": False, "reasons": ["the range is too wide to act on"]}
    shown = ToolBox(data, cfg, ledger, [], ai_estimate=bad).call("estimate_hidden_sources", {})
    assert "ai_share" not in shown and "range" not in shown and shown["reasons"]
    good = {**estimate, "reliable": True, "reasons": []}
    assert ToolBox(data, cfg, ledger, [], ai_estimate=good).call("estimate_hidden_sources", {})["range"]
    assert "error" in ToolBox(data, cfg, ledger, []).call("estimate_hidden_sources", {})


class Recorder(ScriptedClaude):
    def create(self, **kw):
        self.seen = kw
        return super().create(**kw)


@pytest.mark.parametrize("on", [False, True])
def test_switch_controls_tool_instructions_and_files(cfg, tmp_path, on):
    cfg = copy.deepcopy(cfg)
    cfg["agent"]["ai_estimate"] = on
    run_week.reset(cfg, tmp_path)
    plan = PLAN[:1] + ([("estimate_hidden_sources", {})] if on else []) + PLAN[1:]
    claude = Recorder(plan)
    run_week.run(claude, cfg, tmp_path)
    assert ("estimate_hidden_sources" in {t["name"] for t in claude.seen["tools"]}) == on
    assert (ESTIMATE_RULES in claude.seen["system"]) == on
    assert (tmp_path / "outputs" / "hidden_sources.json").exists() == on
    assert (tmp_path / "data" / "visits.csv").exists() == on
    assert all(t["ok"] for t in json.loads((tmp_path / "outputs" / "trace.json").read_text()))


def test_it_is_off_in_the_live_config(cfg):
    assert cfg["agent"]["ai_estimate"] is False


def test_compare_runs_both_sides_and_resumes(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(suite, "COMPARE", tmp_path)
    names = ["healthy_account"]
    assert suite.compare(ScriptedClaude(PLAN), cfg, names, repeats=1) == {"finished": 2, "planned": 2}
    assert (tmp_path / "with" / "healthy_account_1" / "outputs" / "hidden_sources.json").exists()
    assert not (tmp_path / "without" / "healthy_account_1" / "outputs" / "hidden_sources.json").exists()
    # Finished runs are kept: a client that can't be called changes nothing.
    assert suite.compare(None, cfg, names, repeats=1) == {"finished": 2, "planned": 2}
    # A failed run is reported as missing, not counted.
    assert suite.compare(None, cfg, names, repeats=2) == {"finished": 2, "planned": 4}
    assert "Incomplete: 2 of 4" in (tmp_path / "RESULTS.md").read_text()
    assert "All except healthy_account" in (tmp_path / "RESULTS.md").read_text()
    sides = {s: json.loads((tmp_path / s / "healthy_account_1" / "result.json").read_text())["instructions"]
             for s in ("with", "without")}
    assert sides["with"] != sides["without"]


# ---------- the before-and-now alarm ----------

@pytest.fixture(scope="module")
def expensive(cfg, tmp_path_factory):
    """A shop used while building the alarm, where Google's real cost doubles."""
    folder = tmp_path_factory.mktemp("expensive")
    off = {"enabled": False}
    demo = suite._merge({**cfg["demo"], "seed": 901}, {"planted": {
        "meta_cpa_doubles": {"channel": "google_search", "efficiency": 0.5, "from_day": 60},
        "linkedin_no_results": off, "google_promo_spike": off}})
    generate_history(demo, folder)
    write_visits(demo, folder)
    return folder


@pytest.mark.parametrize("survey_only", [False, True])
def test_alarm_rings_when_googles_real_cost_doubles(expensive, account, tmp_path, survey_only):
    cost = save_estimate(expensive, tmp_path / "e.json", 901, survey_only)["google_cost"]
    assert cost["rose_40_percent"] and cost["change"] >= 1.4 > cost["change_with_ai_left_in"]
    calm = save_estimate(account, tmp_path / "e.json", 42, survey_only)["google_cost"]
    assert calm["can_compare"] and not calm["rose_40_percent"]


def test_alarm_needs_enough_recent_answers(expensive):
    from hidden_source.account import google_cost_change
    sales = load_account(expensive)
    recent = sales["date"] >= "2026-10-12"
    sales.loc[recent, ["survey_answer", "followup_answer"]] = ""
    assert google_cost_change(sales, pd.read_csv(expensive / "daily.csv"), 901)["can_compare"] is False


def test_hidden_share_stays_hidden_in_the_cost_comparison(cfg, expensive, tmp_path):
    e = save_estimate(expensive, tmp_path / "e.json", 901)
    data = DemoSource(cfg, expensive).load()
    shown = ToolBox(data, cfg, {"daily_budgets": {}}, [], ai_estimate={
        **e, "reliable": False, "reasons": ["r"]}).call("estimate_hidden_sources", {})
    assert shown["google_cost"]["rose_40_percent"]
    assert "ai_part" not in json.dumps(shown) and "ai_share" not in shown


def test_budget_rules():
    problem = {"cut": "google_search"}
    call = lambda exp, change: suite.right_google_call({"expected": exp, "google_change": change})
    assert call(problem, -0.2) and not call(problem, 0) and not call(problem, -1)
    assert call({"cut": None}, 0) and not call({"cut": "meta"}, -0.1)


def test_budget_shops_are_new_and_balanced():
    from hidden_source.grade import ACCOUNT_SEEDS, COST_SEEDS
    seeds = {s["demo"]["seed"] for s in suite.BUDGET_SCENARIOS.values()}
    assert len(seeds) == 12
    assert not seeds & ({*ACCOUNT_SEEDS, *COST_SEEDS, *range(900, 920)} | {s["demo"]["seed"] for s in suite.SCENARIOS.values()})


def test_budget_run_covers_all_three_sides(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(suite, "BUDGET", tmp_path)
    shop = "google_doubles_901"  # not one of the 12, so the real test stays unseen
    monkeypatch.setitem(suite.ALL_SCENARIOS, shop, {"about": "x", "demo": {"seed": 901}})
    done = suite.compare(ScriptedClaude(PLAN), cfg, [shop], 1, sides=tuple(suite.SIDES), folder_name="budget")
    assert done == {"finished": 3, "planned": 3}
    methods = {s: json.loads((tmp_path / s / f"{shop}_1/outputs/hidden_sources.json").read_text()).get("method")
               for s in ("with", "survey")}
    assert methods == {"with": None, "survey": "survey only"}
    assert "| Shop |" in (tmp_path / "RESULTS.md").read_text()
    # At the spending limit nothing new starts, and finished runs are kept.
    done = suite.compare(None, cfg, [shop], 2, sides=("with",), folder_name="budget", limit=0)
    assert done == {"finished": 1, "planned": 2}


def test_budget_verdict():
    def shop(side, i, change):
        expensive = i < 6
        return {"scenario": f"s{i}", "side": side, "google_change": change, "instructions": side,
                "expected": {"cut": "google_search" if expensive else None}, "tokens": {"input": 1, "output": 1}}
    runs = [shop(side, i, -0.2 if i < 6 and side != "without" else 0.0) for side in suite.SIDES for i in range(12)]
    report = suite.budget_report(runs, 36)
    assert "The alarm passes" in report and "does not earn" in report
    # One healthy shop cut is enough to fail.
    runs[23]["google_change"] = -0.2
    assert "does not pass" in suite.budget_report(runs, 36)
