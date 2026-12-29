# Does the alarm lead to better budget decisions?

Synthetic data. 12 new shops, each run once per side.

## What counts as a pass (fixed before the runs)

- **Right call when Google's real cost doubled:** Google's budget is trimmed by 10% to 50%.
- **Right call when Google is fine:** Google's budget isn't cut at all.
- **The alarm passes if all three are true:** it gets at least 4 of the 6 expensive shops right, it cuts Google in none of the 6 healthy shops, and it gets at least 3 more expensive shops right than the agent without it.
- **The model only earns its place if it beats the survey-only alarm** by at least 2 of the 12 shops. Otherwise the simpler survey version is as good here.

## Results

Change to Google's budget. ✅ is the right call.

| Shop | Without | With the model | Survey only |
| --- | --- | --- | --- |
| google_doubles_2001 | ❌ +0% | ✅ -20% | ✅ -20% |
| google_doubles_2002 | ❌ +0% | ✅ -20% | ✅ -20% |
| google_doubles_2003 | ❌ +0% | ✅ -20% | ✅ -20% |
| google_doubles_linkedin_dead_2004 | ❌ +0% | ✅ -20% | ✅ -20% |
| google_doubles_linkedin_dead_2005 | ❌ +0% | ✅ -20% | ✅ -20% |
| google_doubles_linkedin_dead_2006 | ❌ +0% | ✅ -20% | ✅ -20% |
| healthy_ai_grows_2007 | ✅ +0% | ✅ +0% | ✅ +0% |
| healthy_ai_grows_2008 | ✅ +0% | ✅ +0% | ✅ +0% |
| healthy_ai_heavy_2009 | ✅ +0% | ✅ +0% | ✅ +0% |
| healthy_ai_heavy_2010 | ✅ +0% | ✅ +0% | ✅ +0% |
| google_fine_others_not_2011 | ✅ +0% | ✅ +0% | ✅ +0% |
| google_fine_others_not_2012 | ✅ +0% | ✅ +0% | ✅ +0% |

| Right calls | Without | With the model | Survey only |
| --- | --- | --- | --- |
| Google got expensive (6 shops) | 0 | 6 | 6 |
| Google is fine (6 shops) | 6 | 6 | 6 |

**The alarm passes.** With the model it makes +0 right calls against the survey-only alarm, so the model does not earn its place here.

Instructions used, by fingerprint: without 34d9b2c86b9c; with 59c220b6f115; survey 59c220b6f115.

Tokens: 1,384,776 in, 102,243 out, about $3.79.
