"""The public app's numbers: they add up, and they match what the agent and the answer key say."""
import importlib.util
import json
from pathlib import Path

import pytest

pytest.importorskip("sklearn")  # the model's packages are in hidden_source/requirements.txt

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_app", ROOT / "site" / "build_app.py")
build_app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_app)


def test_app_data(tmp_path, monkeypatch):
    monkeypatch.setattr(build_app, "OUT", tmp_path / "data.js")
    monkeypatch.setattr(build_app.export, "OUT", tmp_path / "dashboard.json")
    d = build_app.main()
    assert (tmp_path / "data.js").read_text().endswith(";\n")

    # 100 dots, and AI never gets credit from clicks
    assert sum(n for *_, n in d["of_100"]) == 100
    assert not any(credit == "ai_agent" for credit, *_ in d["of_100"])
    truth = json.loads((build_app.SHOP / "data" / "ground_truth.json").read_text())["channels"]
    ai = sum(n for _, cause, n in d["of_100"] if cause == "ai_agent")
    assert abs(ai - 100 * truth["ai_agent"]["true_share"]) < 2

    # every budget change the agent made is shown, and graded (setting a budget to what it already was isn't a change)
    ledger = json.loads((build_app.SHOP / "state" / "ledger.json").read_text())
    moves = [m for h in ledger["history"] for m in h["moves"] if m["from"] != m["to"]]
    shown = [m for r in d["runs"] for m in r["moves"]]
    assert [(m["channel"], m["from"], m["to"]) for m in moves] == [(m["channel"], m["from"], m["to"]) for m in shown]
    assert all(isinstance(m["grade"]["right"], bool) for m in shown)
    assert {c["id"]: c["now"] for c in d["channels"]} == ledger["daily_budgets"]

    # each week tells its story from that week's own estimate, and a replay is labelled
    for r in d["runs"]:
        assert sum(n for *_, n in r["story"]["of_100"]) == 100
        if d["replayed"]:
            est = json.loads((build_app.SHOP / "outputs" / "runs" / f"run_{r['run']}" / "hidden_sources.json").read_text())
            assert est["period"][1] == r["end"] and r["story"]["model"]["share"] == est["ai_share"]
            assert (r["first_time"] is not None) == (r["run"] <= 6)  # later weeks happened once

    # the model's estimate is there, or it says why not
    m = d["model"]
    assert m["reliable"] or m["reasons"]
    if m["reliable"]:
        assert m["range"][0] <= m["share"] <= m["range"][1]
        assert abs(sum(m["dots"].values()) - 100 * m["share"]) < 2

    # the software company test is synthetic, and the page's claims about it hold
    s = d["software"]
    assert "SYNTHETIC" in s["note"] and len(s["companies"]) == 20
    assert all(c["survey"] < c["true"] / 2 for c in s["companies"])
    assert all(abs(c["model"] - c["true"]) < abs(c["survey"] - c["true"]) for c in s["companies"])
