*All data here is synthetic.*

## Last week's moves
First run. Nothing to review.

## What's happening
- **LinkedIn** (flag F1): last 7 days spend $2,138, 8 conversions, CPA $267, ROAS 0.87, against a prior 4-week average of CPA $186 and ROAS 1.03. Daily results are very noisy (0-4 conversions a day). The 3-week CPA is up 18% on flat spend, not the 40% that would force a trim.
- **Google Search**: CPA $24.47, ROAS 7.7, with 3-week CPA down 8%. The AI estimate says 6.2% of all sales started with AI (range 3.9-7.6%). 76% of those were recorded as Google, which is about 9% of Google's recorded sales. Without them Google's CPA is about $27 and ROAS about 7.0, still far above target. The survey shows only 4% AI mentions, so it undercounts. This is a whole-period average, not this week's share.
- **Direct**: about 88% of its recorded sales may have started with AI. It is tiny: 7 conversions, $1,507 revenue.
- **Meta**: CPA $44 vs $58 prior average, ROAS 4.0. The 3-week CPA is flat (1.00x), so this looks like one good week, not a trend.
- **Email**: CPA $5.23, ROAS 32. Stable.
- The latest week is partial (spend about 15% lower), so I didn't read anything into the lower spend.

## Moves
None. Budgets stay at Google $600/day, Meta $500, LinkedIn $300, Email $40. I'm not scaling Meta on one good week.

## Where the models disagree
- Google's credit share runs from 29% (first-touch) to 55% (last-touch), and its ROAS from 3.7 to 7.1. It is above target under every model.
- LinkedIn's implied ROAS is 1.13 (last-touch), 1.6 (time-decay), 1.78 (linear), and 2.11 (first-touch and Markov). Target is 1.5. Under every model LinkedIn is either near or above target apart from last-touch, so a cut isn't justified yet.

## Test to run
LinkedIn geo holdout: pause it in about 30% of matched regions for 4 weeks. Measure total sales across all channels, including direct and self-reported LinkedIn. Cut LinkedIn if the lost revenue is less than the spend saved.

## Confidence
Medium. I'd cut LinkedIn 15-30% now if its 3-week CPA rises 40% or more on flat spend, or if the holdout shows revenue falling by less than the spend saved. I'd scale Meta if its CPA holds below about $52 for 3 more weeks.