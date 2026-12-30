# Hidden Source Model (working name)

Estimates how many sign-ups started with AI but were recorded as Google or direct.

> **Synthetic data.** Every sign-up here is invented. The settings in `config.yaml` are assumptions. Nothing here measures how real buyers behave or what share of real sign-ups AI influences.

**Version 1: data.** An invented B2B marketing content assistant with a free trial.

```bash
python -m hidden_source.generate   # writes data/<strong|weak|none>/signups.csv and truth.csv
python -m hidden_source.grade      # shows how AI buyers differ, and checks for leaks
python -m pytest tests/test_hidden_source.py
```

- `signups.csv` holds what a real company could see. `truth.csv` holds the true sources, and only `grade.py` may open it.
- The three levels share the same buyers and survey answers. Only AI buyers' behavior changes: Strong, Weak, or None (they copy everyone else).
- Leak check: each column alone tries to pick out AI buyers, averaged over 20 fresh histories. 0.5 is a coin flip.
- Known simplifications: AI's daily average stays flat, sign-ups that analytics already labels as AI are left out, and pages viewed has no planted difference.

**Version 2: survey only.** Counts survey answers, with and without the follow-up question. No model yet.

```bash
python -m hidden_source.survey           # each count, with a range around it
python -m hidden_source.grade --survey   # how far each count is from the truth
```

- On the saved Strong data, the survey finds 8% and 14% with the follow-up. The true share is 34%. The model has to beat the 14%.
- Across 10 fresh histories per level, the follow-up count was 19 to 20 points too low every time, and the truth never fell inside its range. The range measures luck, not who chose to answer.
- Known weakness: the keyword rules miss typos such as "chatgtp". Version 4 compares them with a decision model.

**Version 3: first model.** Logistic regression learns from people who answered the survey, then scores those who skipped it.

```bash
pip install -r hidden_source/requirements.txt
python -m hidden_source.model            # each clue's weight and the estimated share
python -m hidden_source.grade --model    # how well it ranks people, and how far off the share is
```

- **It loses to the survey.** On the saved Strong data it estimates 9%, against 14% for the survey with its follow-up and a true share of 34%. Over 10 fresh histories per level, it was further from the truth than the survey every time.
- It ranks people well when there is something to find. Among people who skipped, AUC against the truth averages 0.80 on Strong, 0.57 on Weak and 0.50 (a coin flip) on None.
- Two known causes: AI buyers skip the survey more, and many who answer say "Google". The labels ignore the follow-up question until version 4, which also corrects for skipping.
- Overfitting check: a decision tree with no size limit scores 0.99 on the answers it trained on and 0.56 on held-back answers (Strong). Logistic regression scores 0.78 and 0.76.
- Read the weights with care. First visit, days to sign-up and earlier touches overlap, because a first-visit sign-up always has zero days and zero touches. First visit gets a negative weight (-1.39), yet people who signed up on their first visit named AI about twice as often (10.9% against 5.6%).

**Version 4: corrections and a second model.** Fixes wrong answers and skipped surveys one at a time, then compares two models.

```bash
python -m hidden_source.correct          # the estimate after each fix, with a range around it
python -m hidden_source.grade --correct  # each fix against the truth, on 10 fresh histories per level
```

Average estimate over 10 fresh histories, in percent. The true share is about 35.

| Estimate | Strong | Weak | None |
| --- | --- | --- | --- |
| Survey with follow-up | 15.8 | 15.8 | 15.9 |
| Version 3 model | 11.3 | 10.1 | 10.1 |
| + follow-up labels | 17.8 | 16.0 | 15.9 |
| + label shift correction | 31.3 | 23.4 | 19.7 |

- **With strong clues, the corrected model beats the survey**, in 10 of 10 fresh histories. It misses by 4 points on average, against 19 for the survey. On the saved Strong data it says 30%, against a true 34%.
- **With no clues, it is guessing.** On None the estimate runs from 5% to 34% depending on the history. One number alone doesn't show that, so read the range: on the saved data, 24 to 32 for Strong and 5 to 28 for None. Version 5 sets how wide is too wide to answer.
- **A narrow range can still miss.** The truth sits just outside the saved Strong range. Most of what's left comes from AI buyers who answered but whose answers don't say AI, such as "chatgtp", or "gogle", which never triggers the follow-up.
- **The correction makes one assumption:** AI buyers who skip behave like AI buyers who answer. This synthetic data was built that way. Real buyers may not be, and version 5 tests what happens then.
- **Logistic regression is kept over gradient boosting.** On held-back answers it scores 0.76 against 0.73 on Strong, and it scored higher in 9 of 10 fresh histories at every level. The clues here work mostly on their own, so there are few combinations to learn. Compare the two again on real data.
- **Calibration.** On held-back survey answers the probabilities match on Strong, so they aren't rescaled. For people who skipped they run far too low until the correction, then slightly low. A real company could only run the first check, so a pass there doesn't prove the second.
- The test of a decision model against the keyword rules moved to version 6. Perfect sorting would raise the estimate by about one point.

**Version 5: stress test.** Makes the model's life harder one way at a time, to find where it stops being reliable.

```bash
python -m hidden_source.grade --stress    # the stress tests, 20 fresh histories each. Slow: expect 30 minutes or more
python -m hidden_source.grade --software  # saves the web app's "Model test" numbers. About 4 minutes
python -m hidden_source.grade --warning   # what the "below the survey" check catches. About 10 minutes
```

Typical miss in percentage points, by clue strength (0 = AI buyers act like everyone else, 1 = strong clues). The survey alone always misses by about 19.

| Survey answers | 0 | 0.2 | 0.4 | 0.6 | 0.8 | 1 |
| --- | --- | --- | --- | --- | --- | --- |
| 100 | 17 | 19 | 17 | 19 | 13 | 16 |
| 250 | 17 | 18 | 16 | 13 | 10 | 7 |
| 500 | 19 | 15 | 12 | 7 | 8 | 5 |
| 1,000 | 17 | 16 | 12 | 6 | 6 | 5 |
| 2,000 | 16 | 13 | 8 | 5 | 4 | 4 |

- **It needs enough answers and clues that differ.** Plenty of one doesn't make up for lacking the other.
- **Random missing visits do little harm when the rest is strong.** With 2,000 answers, strong clues and 60% of visits hidden, it still beats the survey in 20 of 20 histories. With fewer answers or weaker clues, missing visits hurt more.
- **It fails badly when AI buyers who skip act like everyone else.** It estimates 5%, against a true 35% and 16% for the survey, with a range of 5 to 6. The narrow range doesn't show that anything is wrong. A real company could contact a random group of people who skipped and ask them.
- **It also comes out too low when AI buyers answer the survey as often as others, or more often.** If they answer twice as often, it estimates 20% against a true 35%, and the survey is closer.
- **A borrowed model isn't safe.** Trained on the B2B tool and tested on the $180 shop (`shop.yaml`), estimates run from 0% to 56% (true share 29%). The other way round, they were too high in all 20 histories (47% on average, true share 35%), partly because only AI buyers arrive direct in the shop. Retrained on its own answers, each company's typical miss is about 3 points.
- **Neither model is best everywhere.** On a dataset where clues only work in pairs, gradient boosting gets closer from about 1,000 to 2,000 answers and overfits below that. On the usual data, logistic regression gives closer totals. Compare both on each company's own answers.

**When the tool says "I can't answer":**

1. Fewer than 500 people answered the survey.
2. The range is wider than 15 points.
3. The model finds fewer AI buyers than the survey with its follow-up.

On 300 estimates that weren't used to choose the first two checks, the rule blocked 140 of the 146 bad ones (off by more than 10 points) and 107 of the 154 usable ones. With 60% of visits hidden, it blocked 373 of 385 bad ones and 175 of 215 usable ones.

The third check is for skippers who behave differently. On 20 new histories, it caught 20 of 20 when AI buyers who skip act like everyone else, and 17 of 20 when they are halfway. It raised no false alarms on 132 usable estimates. It can raise them when AI buyers answer as often as others or slightly more often: it flagged 3 of 13 usable estimates there.

**Passing the rule isn't proof.** It means no problem was found. Of the estimates it let through, 6 of 53 were still bad with nothing hidden, and 12 of 52 (about 1 in 4) with 60% of visits hidden.

**Known gap, not measured yet:** if only some of the AI buyers who skip act like everyone else, the total can be clearly too low but still above the survey's, and nothing warns the company. That is why it's worth asking a random group of people who skipped.

**Version 6: the agent reads the estimate.** Before each run, `account.py` trains on the $180 shop's own sales and saves one estimate. The agent's `estimate_hidden_sources` tool reads it. When the estimate isn't reliable, the agent gets the reasons and no numbers. It's switched on in the live weekly run since version 6 finished (`ai_estimate` in the main `config.yaml`). To try a change without touching the live data, start the "Weekly run" workflow with `practice` ticked.

```bash
python -m hidden_source.grade --account   # the shop's estimate against the truth. About a minute
python -m evals.suite --compare           # the agent with and without the tool. 48 paid agent runs
```

- **In this shop the model doesn't beat the survey, because the survey is already close.** Over 20 fresh shops the true share averages 23% of all sales. The survey with its follow-up misses by 0.9 points on average, and the model by 1.0. AI buyers here answer as often as everyone else, so few are missing from the survey.
- **The tool refused to answer in 9 of those 20 shops**, always because the model came out below the survey, although every estimate was within 3 points of the truth.
- **That check stays strict on purpose.** A looser version, refusing only when the survey is above the whole range, was tested on 20 new histories. When AI buyers who skip act halfway like everyone else, it caught 5 of 20 bad estimates. The strict one caught 17.
- Known simplification: only AI buyers arrive direct in this shop, which makes them easier to find than in a real one.
- **Fairness of the with-and-without test.** The estimate's instructions were edited once, after a first run on `healthy_account`, where the agent wrongly wrote that the survey undercounts. They were then frozen for every run in the test. That scenario is no longer unseen, so results are reported with and without it. The tool was also designed knowing that the earlier agent failed `problems_swapped`.
- **The tool didn't improve the agent's score.** Over 48 runs, it passed 182 of 189 checks with the estimate and 184 of 189 without it ([results](../evals/compare/RESULTS.md)). Leaving out `healthy_account`, it's 167 and 169 of 174. With three runs per scenario, gaps this small can be luck.
    - *Google's rising costs (`problems_swapped`): missed in 3 of 3 runs both ways.* With the tool, the agent took the AI sales out and Google's return fell from about $7.60 to $5.90 per $1. That is still far above the $1.50 target. The estimate is one average for the whole period, so it couldn't show that Google's true cost had recently doubled. The agent also has a rule for rising costs, but it starts at 40%, and Google's reported cost per sale had risen 30%. So both rules said to leave Google alone. The agent followed them, tested Google instead of cutting it, and the rules haven't been changed.
    - *Email's missing credit: spotted in 18 of 21 runs with the tool and 19 of 21 without.* The estimate only covers AI, so it can't show which sales email started.
    - The tool refused to answer in 4 of the 8 scenarios.
- **One check was corrected after the runs.** "Explained the AI-driven buyers" looked for words such as "ChatGPT" and missed "started with AI", the wording the tool's instructions ask for. Before the correction, the tool side scored 176. Both sides were re-scored with the same check, without new agent runs.

**Version 6, second attempt: compare before with now.** Tonishqa's idea: one average can't show a change, so split it by period. The model still learns from every answer. The AI chances are then added up separately for the last 3 weeks and the weeks before.

```bash
python -m hidden_source.grade --cost   # does the alarm spot Google's hidden cost rise? Under a minute
python -m evals.suite --budget         # does it lead to better budget decisions? 36 paid agent runs
```

- **The alarm:** Google's real cost per sale is up 40% or more, the agent's existing rule. It counts Google sales with no earlier click from another channel, minus AI. For the budget test, the survey-only version of the sum also had to agree. That was dropped afterwards (see the end).
- **Without the agent, on 40 new shops per case:** when Google's real cost doubles, it rings in 30 of 40. With AI left in, it rings in 0 of 40. When the cost rises 54%, it rings in only 3 of 40, so it's an alarm for big jumps.
- **No false alarms in 164 healthy shops.** In another 36 healthy shops, almost all with very little AI, it couldn't compare, because fewer than 100 Google buyers had answered the survey in the last 3 weeks.
- **The survey alone does slightly better here.** The same alarm without the model rings in 34 of 40 and 9 of 40, also with no false alarms. AI buyers in this shop answer as often as everyone else, so the survey has little to correct.
- **Limits:** each period covers fewer people than the whole. It assumes AI buyers behave the same over time. The demo shop always records an earlier click for someone who came from an email or another ad first, and real tracking would miss some.
- **When the overall share isn't reliable, the agent still sees the cost comparison,** because counting too few AI buyers makes the alarm miss a rise instead of inventing one. The share itself stays hidden.
- **With the alarm, the agent made better budget decisions.** On 12 new shops ([results](../evals/budget/RESULTS.md)), with the instructions frozen and what counts as a pass fixed first:

| Right calls on Google | No alarm | Alarm with the model | Survey-only alarm |
| --- | --- | --- | --- |
| Real cost doubled (6 shops): trim it | 0 | 6 | 6 |
| Google is fine (6 shops): don't cut it | 6 | 6 | 6 |

- **It passed, and the model didn't earn its place in this shop.** The survey-only alarm made the same 12 right calls.
- **Read 6 of 6 with care.** The alarm rang in all six expensive shops, but in the larger check it rang in 30 of 40, so some shops like these would be missed. The agent is told to trim when it rings, so this shows that the alarm works and that the agent follows it, not that the agent found the problem by itself. Smaller cost rises weren't tested here.
- The 36 runs used about $3.79 of credits, worked out from the tokens.

**Where the model earns its place: shops where AI buyers skip the survey.** Same alarm, no agent. 4 of 10 people answer the survey, but only 2 of 10 AI buyers, as at the B2B company.

```bash
python -m hidden_source.grade --skips   # under a minute
```

| Alarm rings, out of 40 new shops | Model | Survey only | Both must agree |
| --- | --- | --- | --- |
| Google's real cost doubles | 39 | 26 | 26 |
| Google's real cost rises 54% | 18 | 1 | 1 |
| Google is fine (200 shops) | 0 | 0 | 0 |

- **Why the survey falls behind:** it counts too few AI buyers, so some of the inflation stays in Google's recent sales and hides the rise. The model adjusts for skipping.
- **When AI buyers answer as often as others, the two tie:** 37 of 40 each when the cost doubles, 18 and 19 when it rises 54%, no false alarms.
- **The alarm changed because of this.** Requiring both to agree meant the model could never beat the survey. Now the model decides alone, and it needs 50 recent answers from Google buyers instead of 100. Both changes were chosen on 40 shops per case, and the numbers above come from 40 others.
- **The budget test still stands.** In all 12 of its shops, the new alarm gives the same answer as the old one.
- **Not tested:** AI buyers who skip and also behave like everyone else (Sam, version 5). The model would count too few of them, so this alarm would probably miss rises.

**Tonishqa's rule for choosing an alarm.** If AI buyers answer as often as others, trust the survey. If they answer less, trust the model. A company can't see how often AI buyers answer, so the check compares the two overall AI shares instead: close means use the survey, model clearly higher means use the model, model clearly lower means no answer. "Clearly" is more than 6 points of the Google and direct sales, chosen on one set of shops and scored on fresh ones.

| Expensive shops caught, out of 40 | Model | Survey only | Both must agree | Choosing rule |
| --- | --- | --- | --- | --- |
| Answer equally, cost doubles | 36 | 36 | 34 | 36 |
| Answer equally, cost rises 54% | 14 | 18 | 13 | 18 |
| AI buyers skip, cost doubles | 40 | 27 | 27 | 40 |
| AI buyers skip, cost rises 54% | 13 | 2 | 2 | 13 |
| **Total of 160** | **103** | **83** | **76** | **107** |

- No version raised a false alarm in 400 healthy shops, and every shop could be compared.
- **The rule picked the better alarm in all four rows, but it doesn't clearly beat the model alone.** 107 against 103 can be luck. The agent keeps using the model alone, because it's simpler.
- The "no answer" part never came into play, so it's untested here. It's meant for skippers who behave like everyone else (Sam, version 5).

**Claude against the keyword rules.** Claude Haiku 5.5 and the rules sorted the same typed answers. Claude did it three times.

```bash
python -m hidden_source.grade --sorter   # needs an API key, costs under a cent
python -m hidden_source.grade --typos    # free: when do unreadable AI answers matter?
```

| Sorted right | Keyword rules | Claude |
| --- | --- | --- |
| The 48 phrases this data uses | 45 | 48, 48, 48 |
| 95 new messy answers | 37 | 93, 95, 94 |

- Of the 24 new answers that meant AI, the rules missed 14 and Claude missed none. The rules also called 3 other answers AI, such as "coworker who loves AI tools".
- **Cost:** about 1 cent per 1,000 answers, worked out from the tokens used.
- **When it matters:** at the B2B company, with 5,126 Google and direct sign-ups and 1,787 true AI buyers, the model finds 1,672 if every AI answer is readable. It finds 1,603 if 1 in 10 can't be read, 1,542 if 3 in 10 can't, and 1,464 if half can't.
- **So for this data it barely matters.** "chatgtp" is the only AI phrase here that the rules miss, about 1 answer in 10. If real answers were as messy as the new list, the rules would miss more than half and it would matter.
- **Limits:** Claude wrote the 95 answers and their key, and made them messy on purpose, so they don't show how often real people make typos. The rules could also be improved with more keywords.
- The project keeps the keyword rules for now.
