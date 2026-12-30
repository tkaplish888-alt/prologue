"""Replay the demo shop's six weeks from the start, with the AI estimate on and
the email fix in. SYNTHETIC DATA.

    python -m evals.replay            # six agent runs (needs ANTHROPIC_API_KEY)

The six saved weeks were run before the estimate was switched on, so none of
those decisions used it. This starts the same shop again and runs the weeks in
order. Each week's budgets shape the next week's sales, as they did live.

Everything goes in evals/replay/. The live shop (data/, state/, outputs/) is only
read, never changed. On 2026-12-30 the owner chose to carry the live shop on from
this replay, so its files were copied over. The first history is in git at b69ff71.

Rules fixed before the run:
- The first complete replay is the one that counts, whatever it shows. A finished
  week is never run again. If it stops halfway, the same command carries on.
- It is not a test on unseen data: the email fix was built after looking at week 6.
- Claude can answer differently each time, so this is one possible history.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import yaml

from evals.suite import ROOT, dollars, instructions_id

REPLAY = ROOT / "evals" / "replay"
WEEKS = 6
STOP_AT = 1.20  # dollars. No new week starts past this; one week costs about $0.11.


def _log(root: Path) -> list:
    path = root / "state" / "agent_log.json"
    return json.loads(path.read_text()) if path.exists() else []


def replay(client, cfg: dict, root: Path = REPLAY, weeks: int = WEEKS) -> list:
    """Run the weeks still missing. Returns the replay's log."""
    from agent import evaluate
    from agent.run_week import reset, run

    if cfg["action_mode"] != "demo" or cfg["data_source"] != "demo" or cfg["agent"]["ai_estimate"] is not True:
        raise SystemExit("The replay needs the demo shop with the AI estimate on.")
    while (done := len(_log(root))) < weeks:
        spent = sum(dollars(e["tokens"]) for e in _log(root))
        if spent >= STOP_AT:
            raise SystemExit(f"Stopped after week {done}: ${spent:.2f} spent.")
        # Work on a copy, and keep it only if the week finishes. Otherwise a crash
        # could leave a week of sales behind with no decision, and add it twice.
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "shop"
            if done:
                shutil.copytree(root, work)
            else:
                reset(cfg, work)
            entry = run(client, cfg, work)
            if root.exists():
                shutil.rmtree(root)
            shutil.copytree(work, root)
        cost = spent + dollars(entry["tokens"])
        print(f"week {entry['run']}: {describe(entry['moves'])}, ${cost:.2f} so far", flush=True)
    # What the agent did the first time, so the page can show both. Written once: the
    # live shop now carries on from the replay, so its log no longer holds the first time.
    if (root / "first_time.json").exists():
        return _log(root)
    live = json.loads((ROOT / "state" / "agent_log.json").read_text())[:weeks]
    (root / "RESULTS.md").write_text(report(_log(root), live))
    (root / "first_time.json").write_text(json.dumps(
        [{"run": e["run"], "moves": [{k: m[k] for k in ("channel", "from", "to")} for m in e["moves"]]} for e in live], indent=2))
    evaluate.main(root)  # only now, after every decision is made
    return _log(root)


def describe(moves: list) -> str:
    return ", ".join(f"{m['channel']} ${m['from']:.0f} to ${m['to']:.0f}" for m in moves) or "no change"


def report(log: list, live: list) -> str:
    lines = ["# Six weeks again, with the AI estimate and the email fix", "",
             "Synthetic data. One replay, in order, from the same starting shop. The email fix was built "
             "after looking at week 6, so this is not a test on unseen data.", "",
             "| Week | Data up to | Agent then | Agent in the replay |", "| --- | --- | --- | --- |"]
    for new, old in zip(log, live):
        lines.append(f"| {new['run']} | {new['data_end']} | {describe(old['moves'])} | {describe(new['moves'])} |")
    return "\n".join(lines + ["", f"Instructions, by fingerprint: {instructions_id(True)}. "
                              f"About ${sum(dollars(e['tokens']) for e in log):.2f}."]) + "\n"


def main():
    import anthropic
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    replay(anthropic.Anthropic(max_retries=5), cfg)
    print((REPLAY / "RESULTS.md").read_text())


if __name__ == "__main__":
    main()
