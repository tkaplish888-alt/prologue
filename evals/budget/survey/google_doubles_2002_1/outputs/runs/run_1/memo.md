*Synthetic data throughout.*

## Last week's moves
First run, nothing to review.

## What's happening
- Direct conversions: 12/wk (Aug 3) to 47-57/wk in the last two weeks. Spend was flat (0.99x). Survey AI answers rose from 9% to 23%, which matches the estimator: 23.7% of sales started with AI (range 22-25.3%, and the survey share is also 23.7%). That is a period average, not this week's share. 93% of direct and 21% of Google sales are in that bucket.
- Google: reported CPA is flat (18.34 earlier vs 18.36 over the last 3 weeks). Stripping AI-started sales (21% of its sales) gives about $23 CPA and ROAS of about 8.9, against the reported 11.2. The estimator's cost per real Google sale went from 53.32 to 85.78 (+61%, rose_40_percent=true). AI-started share of Google sales went from 33% to 60%.
- Meta: CPA 59.01 vs 61.21 (0.96x), ROAS 3.4. LinkedIn: CPA 154 vs 148 (1.04x), ROAS 1.56 last 7 days. Email: CPA 19.12 vs 18.16 (1.05x). No sustained drops of 40% or more in these three.

## Moves
- Google Search: $600 to $480/day (-20%). The 40% cost rule applies, and ROAS is still above the 1.5 target under every model.
- No change to LinkedIn, Meta or email. LinkedIn is below target only under last-touch (1.26). Other models give 1.7-2.3, so I'm not cutting it.

## Where the models disagree
- Google's credit share runs 34% (first touch) to 65.5% (last touch). Its implied ROAS is 5.3-10.3, above target in all models, but its true value is unclear.
- Email runs 4.4% (last touch) to 25.9% (first touch), implied ROAS 10-60. It is probably undervalued by last click; I'm not scaling it on one model.

## Test to run
Google geo holdout: pause Google in about 20% of matched regions for 4 weeks. Measure total sales across all channels, plus survey answers for Google and AI. This gives the incremental cost per Google sale.

## Confidence
Medium. The estimator is reliable, but it catches mostly large jumps. I would reverse the trim if the holdout shows Google's incremental CPA near its reported ~$18, or if total sales fall more than the trim would explain.