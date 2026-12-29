*All data here is synthetic.*

## Last week's moves
First run. There were no earlier moves to review.

## What's happening
- **Email is broken or dark.** It had 0 conversions from 10-17 to 10-31 and spent $752 over those 15 days. Daily spend climbed from $39 to $60. Its earlier weekly CPA was about $20. Newsletter self-reports fell from about 10% to 0% in the last two weeks. That points to a failed send or tracking, not weak demand.
- **Direct is rising with no matching spend.** Direct conversions went from 3.1 to 6.9 a day, and weekly sales from 33 to 48 or more. Paid spend moved 1.01x. Self-reported AI answers rose from 11% to 22%.
- **AI share: not estimable.** The estimate tool returned reliable=false because its model finds fewer AI buyers than the survey does. I am not giving a number. This means I can't adjust Google's CPA or ROAS for sales that started with AI.
- **Google Search** is stable: CPA $17.94 against $16.55 in the prior 4-week average, and ROAS 10.26. The last week has 6 days of data, so its lower spend isn't a cut.
- **Meta** is stable at CPA $53.64 and ROAS 3.44.
- **LinkedIn** shows last-touch ROAS of 0.98 last week (1.14 over the period). Its CPA is not worsening: 3-week CPA $140 against $174 earlier.

## Moves
- **Email:** daily budget $60 to $0. Zero conversions for 15 days is waste. It is easy to reverse once sends and tracking are checked.
- **Google, Meta, LinkedIn:** no change.

## Where the models disagree
- **LinkedIn** is below the 1.5 ROAS target only under last-touch (1.14). It is above target under first-touch (2.33), linear (1.92), time-decay (1.7) and Markov (2.27). The policy says to cut only if it is below target under every model, so I'm leaving it.
- **Google** credit ranges from 36% (first-touch) to 66% (last-touch). Implied ROAS is 5.7 to 10.4.
- **Email** implied ROAS is 7.9 to 47.7 under the models. That is historical value and does not offset 15 days of zero results.

## Test to run
1. **LinkedIn:** a 4-week holdout on 20% of target accounts. Cut if lift is below 1.5 ROAS.
2. **Google brand search plus direct:** a regional brand-search holdout for 4 weeks. Add an AI-assistant option and a free-text field to the post-purchase survey. This should show how much of Google and direct started with AI.

## Confidence
Medium overall. Confidence in the email pause is high. Confidence on direct, Google and LinkedIn is low until the tests report. A reliable AI estimate, or a holdout showing Google's lift near its last-touch figure, would change my mind. If email's zero is a tracking failure and sends are actually going out, restore it.