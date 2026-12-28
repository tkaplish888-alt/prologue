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
