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
