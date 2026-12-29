*All data is synthetic.*

## Last week's moves
First run. No prior moves to review.

## What's happening
- **Direct / untracked (F1):** Direct went from 6.0 to 19.8 conversions/day (3.3x) on 0.99x paid spend. Last 7 days it was 160 conversions vs a 119.5 prior-4-week average. "Asked ChatGPT" went from 10% of answers (Aug 3) to 27% (Oct 26). Combined with "AI assistant", AI answers went from 17% to 36%. The likely driver is AI assistants, not paid.
- **Google Search:** CPA fell from $14.95 to $10.41 over the last 3 weeks (-30%) on flat spend. Reported ROAS is 19.4. Some of this may be Google capturing AI-driven demand, so I'm not scaling it.
- **Meta:** The last-3-week CPA is $64.68 vs $57.95 earlier (+12%). The last 7 days are $78.65 vs a $55.12 prior average (+43%), but that rests on about 45 conversions with daily CPA swinging $36–$141. ROAS is 2.52, above the 1.5 target. This is not yet a sustained 40% drop, so I'm watching it.
- **LinkedIn:** CPA is $157 vs $149 (+5%), reported ROAS 1.47. Last-touch implied ROAS is 1.24, below the 1.5 target.
- **Email:** CPA is $17.12 vs $19.96, stable and cheap at $281/week.

## Moves
None. Current daily budgets: Google $600, Meta $500, LinkedIn $300, Email $40. No channel has zero results, and no channel has a sustained CPA rise of 40% or more on flat spend. LinkedIn is above target under 4 of 5 models (time-decay 1.75, linear 1.97, Markov 2.41, first-touch 2.45), so a cut isn't supported.

## Where the models disagree
- Google's credit share ranges from 42% (first-touch) to 64% (last-touch).
- Email's share ranges from 3% (last-touch) to 17% (first-touch). Its implied ROAS is 9.7 to 55.
- LinkedIn's ROAS ranges from 1.24 to 2.45. Only last-touch puts it below target.
- Meta's ROAS ranges from 3.15 to 4.56, above target under every model.
- None of these models can see the AI-assistant source.

## Test to run
1. **LinkedIn:** a 4-week geo holdout (~20% of regions paused). Measure total conversions across all channels. Cut if incremental ROAS is below 1.5.
2. **Google branded search:** a 3-week holdout in ~25% of regions. This checks how much of Google's gain is harvested rather than created demand.

## Confidence
Medium overall. I'd change my mind if:
- Meta's CPA stays above $75 next week, in which case I'd trim it 15–30%.
- Direct falls back while the AI share stays high.
- A holdout shows LinkedIn's incremental ROAS is below 1.5, in which case I'd cut it.