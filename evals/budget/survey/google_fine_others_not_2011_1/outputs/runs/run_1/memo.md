*All data in this report is synthetic.*

## Last week's moves
First run. There is nothing to review.

## What's happening
- **LinkedIn:** 0 conversions from 2026-10-18 to 10-31. It spent $5,284 in that time, and daily spend rose from ~$300 to ~$425. Before that its CPA was ~$152 and ROAS ~1.1, which is already below the 1.5 target on a last-click basis. The zero could be a tracking break, but zero results is waste either way.
- **Meta:** CPA is $120 over the last 3 weeks vs $67 before, up 1.78x. Spend is flat at ~$3.5k/week. Weekly conversions fell from ~56 to ~28 starting the week of 10-05. Self-reported Instagram/Facebook share fell from ~16% to ~9%, so some of the drop looks real.
- **Email:** CPA is $26.9 vs $17.7 before, up 1.52x. Spend is flat at ~$280/week. Weekly conversions fell from 15-18 to 6-9.
- **Google:** Reported CPA is $17.1 vs $20.2 before, so it improved. The AI estimate puts 19% of Google's recorded sales as having started with AI (range 19.1-22.5% overall). Without those sales, CPA is roughly $21 and ROAS roughly 9.6, still far above the 1.5 target. Cost per real sale fell 17%, and rose_40_percent is false, so no cut. This estimate usually misses small rises.
- **Direct:** Conversions rose 3.7x. Per the estimate, 93% of direct sales started with AI. The estimate (20.8%) matches the survey (20.8%). Both are period averages, not this week's share.

## Moves
- LinkedIn: $450/day -> $0. 14 days with no conversions.
- Meta: $500/day -> $400. CPA is up 1.78x, but every attribution model puts ROAS at 2.5 or higher, so this is a trim, not a cut.
- Email: $40/day -> $34. Small trim, low confidence.
- Google: unchanged at $600/day.

## Where the models disagree
- **Google:** credit share runs from 38% (first-touch) to 69% (last-touch). ROAS is above target under every model (5.4-9.7).
- **Email:** ROAS runs from 9.8 (last-touch) to 50.9 (first-touch). Its true value is unknown, so I trimmed only slightly.
- **LinkedIn:** ROAS is 1.0-2.0 across models, against a target of 1.5. That is a historical average and does not explain the current zero conversions.

## Test to run
- **Meta:** a 3-week geo holdout in ~20% of regions, plus an audit of the pixel and conversion API around 2026-10-02.
- **Email:** a 4-week holdout of 10-20% of the send list, plus a deliverability check from 2026-10-18.
- **LinkedIn:** before any restart, verify tracking. If it is fine, restart at a small budget.

## Confidence
Medium overall. I would change my mind if:
- LinkedIn tracking proves broken. Then spend was working and the pause should be reversed.
- The Meta holdout shows total conversions falling in the held-out regions, which would mean Meta is more valuable than last-click shows.
- The email trim is based on small daily counts, so it is the least certain move.