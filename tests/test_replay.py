"""The six-week replay: runs in order, never touches the live shop, survives a crash."""
import hashlib
import json

import pandas as pd
import pytest
import yaml

pytest.importorskip("sklearn")

from evals import replay as r
from tests.test_week2 import PLAN, ScriptedClaude

CFG = yaml.safe_load((r.ROOT / "config.yaml").read_text())


def _live():
    return {p: hashlib.sha256(p.read_bytes()).hexdigest()
            for d in ("data", "state", "outputs") for p in (r.ROOT / d).rglob("*") if p.is_file()}


class Weekly:
    """A stand-in for Claude that starts its script again each week. It can fail one week."""
    def __init__(self, fail_on=None):
        self.messages, self.week, self.fail_on = self, 0, fail_on

    def create(self, **kw):
        if len(kw["messages"]) == 1:
            self.week += 1
            self.script = ScriptedClaude(PLAN)
        if self.week == self.fail_on:
            raise RuntimeError("no connection")
        return self.script.create(**kw)


def test_replay_resumes_after_a_crash_and_leaves_the_live_shop_alone(tmp_path):
    before, root = _live(), tmp_path / "replay"
    with pytest.raises(RuntimeError):
        r.replay(Weekly(fail_on=2), CFG, root, weeks=2)
    assert len(r._log(root)) == 1
    log = r.replay(Weekly(), CFG, root, weeks=2)
    assert [e["data_end"] for e in log] == ["2026-10-31", "2026-11-07"]
    for n, e in enumerate(log, 1):  # each week's estimate saw nothing later than that week
        est = json.loads((root / "outputs" / "runs" / f"run_{n}" / "hidden_sources.json").read_text())
        assert est["period"][1] == e["data_end"]
    daily = pd.read_csv(root / "data" / "daily.csv")
    assert not daily.duplicated(["date", "channel"]).any() and daily["date"].max() == "2026-11-07"
    assert _live() == before


def test_replay_stops_at_the_spending_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "STOP_AT", 0)
    with pytest.raises(SystemExit):
        r.replay(Weekly(), CFG, tmp_path / "replay", weeks=2)
