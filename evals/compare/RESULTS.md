# With and without the AI estimate

Synthetic data. The same scenarios, run with and without the estimate_hidden_sources tool.

| Scenario | Checks passed without | Checks passed with |
| --- | --- | --- |
| baseline_new_seed | 26 of 27 | 27 of 27 |
| subtler_cost_spike | 27 of 27 | 23 of 27 |
| problems_swapped | 20 of 24 | 19 of 24 |
| healthy_account | 15 of 15 | 15 of 15 |
| dark_funnel_heavy | 24 of 24 | 24 of 24 |
| false_alarm_only | 21 of 21 | 21 of 21 |
| unseen_cost_spike_linkedin | 27 of 27 | 26 of 27 |
| unseen_email_goes_dark | 24 of 24 | 21 of 24 |
| **All** | 184 of 189 | 176 of 189 |
| **All except healthy_account** | 169 of 174 | 161 of 174 |

The estimate's instructions were edited after a first run on healthy_account, so that scenario isn't unseen. The last row leaves it out.

Instructions used, by fingerprint: without 34d9b2c86b9c; with f8053772ad79.

## Checks that came out differently

- baseline_new_seed, spotted email's missing credit: passed 2 of 3 without, 3 of 3 with
- subtler_cost_spike, explained the AI-driven buyers: passed 3 of 3 without, 1 of 3 with
- subtler_cost_spike, spotted email's missing credit: passed 3 of 3 without, 1 of 3 with
- problems_swapped, explained the AI-driven buyers: passed 3 of 3 without, 1 of 3 with
- problems_swapped, spotted email's missing credit: passed 2 of 3 without, 3 of 3 with
- unseen_cost_spike_linkedin, explained the AI-driven buyers: passed 3 of 3 without, 2 of 3 with
- unseen_email_goes_dark, explained the AI-driven buyers: passed 3 of 3 without, 1 of 3 with
- unseen_email_goes_dark, spotted email's missing credit: passed 3 of 3 without, 2 of 3 with
