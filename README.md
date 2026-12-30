# Ad Spend Agent

An autonomous AI agent for paid media. Every week it wakes itself up, checks whether last week's budget moves worked, investigates the account with its own tools, reallocates budget, and writes a memo with its full trace. A separate evaluation grades it against ground truth it never sees, including held-out scenarios it wasn't built around.

It's built for the **dark funnel**: more buyers now research in ChatGPT or through AI agents and arrive with no click trail. Click-based attribution then hands their credit to whatever caught the last click, usually branded search. The agent is designed to notice what it can't see and to test rather than guess.

> **Synthetic data.** Every number here is generated. Nothing describes a real ad account or how real buyer agents behave. Connecting a real account means writing one `DataSource` and changing `config.yaml`; the ad platform connectors themselves are not built yet.

## Results at a glance

- **Held-out evals, v1 → v2: 3 of 6 → 6 of 8 scenarios** (42/46 → 61/63 checks), including 2 scenarios added after v1 to check the fix generalizes. Details below and in [`evals/RESULTS.md`](evals/RESULTS.md).
- **Main demo account:** paused the channel spending with no results, trimmed the channel whose costs rose, attributed the direct-traffic surge to AI-assisted buyers instead of paid search, ignored the false alarm, then judged its own moves the following week.
- **Attribution benchmark:** last-click misattributes 44% of credit on the demo account; the best click-based model still misses about 23%, because AI-assisted buyers leave no clicks.

## How it works

1. **Data** (`sources/`): a `DataSource` interface with one method, `load()`. `DemoSource` builds a synthetic account: spend turns into conversions through a diminishing-returns response curve (conversions = max × spend ÷ (spend + k)), so the agent's budget moves change what it sees the next week.
2. **Analysis** (`analysis/`): CPA (spend ÷ conversions), ROAS (revenue ÷ spend), rule-based anomaly flags (leads, not verdicts), and five multi-touch attribution models: first-touch, last-touch, linear, time-decay and Markov (credit by how many sales you'd lose if a channel vanished).
3. **Agent** (`agent/`): Claude with 11 tools. It reviews last week first, investigates, stages budget changes, recommends incrementality tests (geo holdouts), and writes a memo with a verdict on every flag.
4. **Guardrails:** max 15 tool calls per run; no channel can rise more than 50% per run; a minimum ROAS target. In demo mode it moves a simulated ledger. In real-account mode every move becomes a proposal for a human (human-in-the-loop).
5. **Schedule:** GitHub Actions runs it every Monday and commits the memo, trace and ledger.

Tools: `review_last_run`, `get_overview`, `get_flags`, `get_trends`, `drill_down`, `compare_attribution`, `get_self_reported`, `get_ledger`, `set_budget`, `recommend_test`, `write_memo`.

## Evaluation

### Ground truth

The demo account's code decides what actually caused every sale, so it knows the truth no real company has. True causes live in `data/ground_truth.json`. The agent's tools never read it; only the graders do.

| Planted in the main demo account | What a good agent does |
| --- | --- |
| Meta's CPA doubles from day 60 | Trim Meta |
| LinkedIn spends for 14 days with zero conversions | Pause it |
| Email drives ~4x more sales than last-click credits | Flag the gap, test before scaling |
| AI-assisted buyers grow from 5% to 40%, landing as branded search or direct | Explain the lift, don't hand the credit to Google |
| Red herring: a one-week Google promo spike with steady CPA | Dismiss it |

### Held-out evals (`evals/`)

A grader written alongside one demo account can't tell judgment from pattern matching. So `evals/suite.py` generates fresh accounts the agent wasn't built around: new seeds, a subtler cost spike, problems moved to other channels, a healthy account where the right move is restraint, a heavy dark funnel, and a false alarm on its own. Each is graded against what that scenario planted.

**v1: 3 of 6 scenarios** ([`evals/v1/RESULTS.md`](evals/v1/RESULTS.md)). Two failure patterns:

1. It trimmed LinkedIn in three accounts because it was the least efficient channel, even though LinkedIn was still profitable (about $2 back per $1). It ranked channels instead of judging them against a target.
2. When costs rose on Google Search, the rule-based flags missed it (AI-assisted buyers searching the brand prop up Google's reported numbers). The agent noticed the decline but was too cautious to act.

**v2 changes:** a business target (keep a channel if it returns at least $1.50 per $1 under any reasonable attribution model), a `get_trends` tool so it checks every channel, not only flagged ones, and a rule to trim a channel whose costs rose 40%+ over three weeks and test it.

**v2: 6 of 8 scenarios** ([`evals/RESULTS.md`](evals/RESULTS.md)), including both scenarios added after v1. The LinkedIn over-trimming is gone. Still failing:

1. **Swapped problems:** Google's reported CPA rose 30%, under the 40% trigger, and its ROAS stayed far above target, so the agent set a tripwire and a test instead of trimming. Defensible on the numbers it could see, but its true cost per sale had roughly doubled.
2. **Email's missing credit:** in v2 it notes email's wide credit range but no longer calls out that last-click under-credits it. The profitability framing seems to have crowded this out. Next fix.

One run per scenario, so results carry run-to-run noise. Graders are rule-based; when a check failed on wording rather than substance, the check was fixed and saved runs re-scored without new agent calls (`--regrade`).

### Spotting a cost rise that AI buyers hide (`hidden_source/`)

When AI-assisted buyers arrive through Google, they make Google look cheaper than it is. A small machine learning model estimates how many of Google's sales started with AI, and compares Google's real cost per sale in the last 3 weeks with the weeks before.

On 12 new synthetic shops, with the pass criteria fixed first:

| Right calls on Google's budget | Without the alarm | With it |
| --- | --- | --- |
| Google's real cost doubled (6 shops): trim it | 0 | 6 |
| Google is fine (6 shops): don't cut it | 6 | 6 |

It mostly catches big jumps, and in larger checks without the agent it missed some of those too. It's on in the weekly run (`ai_estimate` in `config.yaml`), after a practice run that saved nothing. Details, limits and the earlier version that didn't help: [`hidden_source/README.md`](hidden_source/README.md).

### Leaving healthy email alone

In week 6 the agent cut email 15% because its last-click CPA rose 48%. Email was fine: its first-touch CPA rose only 5%. Buyers still started with the newsletter, but more of them finished on Google. `get_trends` now compares each channel's CPA before and now under all five attribution models. A rise only counts if last click is up 40% and every model is up at least 15%.

A free check on new synthetic shops, without the agent (the 15% was chosen on other shops):

| Email's rise counts as real | Last click only (before) | Every model (now) |
| --- | --- | --- |
| Email is healthy (400 shops): should be none | 18 | 4 |
| Email's real cost doubled (200 shops): should be all | 157 | 150 |

It still misses about a quarter of real doublings, mostly because last click misses them too.

Then the real agent, 6 runs (`python -m evals.suite --email`, [`evals/email/RESULTS.md`](evals/email/RESULTS.md)): it left healthy email alone in all 3 replays of week 6, and trimmed email 20% to 25% in all 3 shops where its cost doubled. Those 3 shops were picked because the rise was confirmed, so this shows what the agent does with a confirmed rise, not how often it finds one.

### The six weeks again, with the model and the email fix

The demo's first six weeks ran before the AI estimate was switched on. `python -m evals.replay` starts the same synthetic shop again and runs those weeks in order (six runs, about $0.73, [`evals/replay/RESULTS.md`](evals/replay/RESULTS.md)). The live shop now carries on from this replay, so the next weekly run is week 7. The first history is in git at `b69ff71`. The web app labels weeks 1 to 6 as a replay.

- **Email:** not cut in week 6. The first time, that cut was a mistake.
- **Meta:** not cut a second time in week 5. By the answer key that cut was right, so here the replay did worse.
- **Google:** left alone both times. The model's warning never rang, so the model didn't change any budget.

It's one replay, two things changed at once, and the email fix was built after looking at week 6. So it shows how the agent uses the model, not that the model improves decisions.

### Attribution benchmark (main demo account)

| Model | Credit in the wrong place |
| --- | --- |
| First-touch | 23% |
| Markov | 24% |
| Linear | 29% |
| Time-decay | 34% |
| Last-touch (what ad platforms report) | 44% |

No model reaches zero, because ground truth includes AI-assisted buyers that no click-based model can see. That gap is why the agent treats model disagreement as uncertainty and recommends tests.

## Run it

On GitHub: add `ANTHROPIC_API_KEY` as a repository secret. **Weekly run** runs every Monday (tick "reset" to start the demo account over). **Held-out evals** runs the scenario suite on demand.

Locally:

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...
python -m agent.run_week --reset   # fresh demo account, first run
python -m agent.run_week           # the simulated week moves on under its budgets, then it runs again
python -m agent.evaluate           # score the main account against ground truth
python -m evals.suite              # held-out scenarios (one agent run each)
python -m evals.suite --dry-run    # build the scenario accounts and list their flags, no agent
python -m pytest tests/            # offline tests, no API key needed
python site/build_app.py           # refresh the web app's numbers (app/data.js)
```

## The web app (`app/`)

The app is called Prologue. It leads with the attribution problem (where buyers really started), and the Ad Spend Agent is the part that acts on it. It's written for marketers, founders and engineers, and runs on the synthetic demo shop. It has four pages:

- **Overview:** the outcome, the decisions and why, and a check against the ground truth.
- **Where sales start:** the same 100 sales by last-touch, by the model and by the ground truth.
- **Decisions:** each weekly run, with the agent's memo and steps.
- **Model and evals:** the classifier's test on 20 synthetic companies, its pipeline, the design choices with their evidence, where it breaks, and the agent's own evals. The results of past tests are typed into `app/index.html`, so update them there if a test is run again.

"Use your own data" previews setup for a real shop. Nothing can be connected yet, and what a visitor ticks there stays on the page.

It's plain HTML, CSS and JavaScript with no build step. `site/build_app.py` (needs `hidden_source/requirements.txt`) works out every number and writes `app/data.js`; `app/app.js` turns those numbers into sentences. The weekly run refreshes the numbers, and Vercel republishes the `app` folder after each push to main.

## Connecting real data

Write a class in `sources/` that implements `load()` and returns the same `SpendData` columns as `DemoSource`, then set `data_source` in `config.yaml` and `action_mode: real`. In real-account mode the ground-truth evaluation doesn't exist; the held-out suite becomes the regression test before changing the agent, and incrementality tests become the real-world scorecard.

Built by [Tonishqa Kaplish](https://tonishqakaplish.com).
