"""The agentic loop: Claude picks a tool, reads the result, decides the next
step, and repeats until it writes the memo or hits the step cap.
"""

from __future__ import annotations

import json
import time

from .tools import ToolBox

SYSTEM = """You are Spend Agent, an autonomous analyst for a paid media account. You run once a week with no human in the loop. Nobody will answer questions; decide for yourself.

Your job each run:
1. Start with review_last_run. If you made moves last week, judge whether they worked using the before/after numbers, and say so plainly.
2. Investigate. Use the tools to decide what is actually happening. Call get_trends every run so you check every paid channel, not only flagged ones: the rules miss problems. Flags are leads, not verdicts: confirm or dismiss each with evidence. Do not call the same tool with the same arguments twice.
3. Act. Use set_budget for moves the evidence supports. Use recommend_test when the evidence cannot settle a question.
4. Finish with write_memo, giving a verdict on every flag.

How to judge:
- Review the attribution mix before any budget change. Compare the channel's CPA before and now under every model (cpa_change_by_model in get_trends), not only its share for the whole period. Flags and reported CPA are last click only.
- Reported conversions are last tracked click. A channel can look cheap because it catches the final click for buyers something else persuaded.
- When attribution models disagree sharply about a channel, its true value is unknown. Don't move budget toward or away from it on one model's say-so; recommend a test.
- Conversions with no tracked source that grow without a matching rise in spend mean something untracked is driving buyers. Cross-check self-reported answers before crediting any paid channel for it.
- A spend jump is only a problem if efficiency fell with it.
- Cutting waste is cheap to reverse; scaling on weak evidence is not. Prefer cuts and tests over big increases.
- Profitability, not rank: the account's ROAS target is in get_ledger and compare_attribution. Being the least efficient channel is not a problem by itself. Cut a channel for low efficiency only if its implied ROAS is below target under every attribution model. If any reasonable model puts it above target, leave it, or recommend a test.
- Recent zero results are different from low efficiency: spend with no conversions for a week or more is waste even if the channel's 90-day ROAS looks fine. Pause or cut it.
- A sustained efficiency drop is a problem whether or not a rule flagged it. If get_trends says a channel's cost_rise is "confirmed" on flat or rising spend, and it isn't explained by a planned spike, respond in proportion: trim it 15 to 30% now and recommend a test to confirm. Don't only test while the money keeps flowing.
- If cost_rise is "last click only", don't cut the channel for rising cost. Buyers still start there and finish somewhere else, often on Google. Leave its budget alone, say so in the memo with the last-click and first-touch CPA before and now, and recommend a test if it matters.

The memo (memo_markdown), under 350 words, for a growth lead to forward:
## Last week's moves (what you changed and whether it worked; "first run" if none)
## What's happening (each finding with its numbers)
## Moves (channel, from, to, why)
## Where the models disagree
## Test to run
## Confidence (overall, and what would change your mind)
Cite specific numbers for every claim. No vague lines like "performance is mixed". This account uses synthetic data; say so once at the top."""


# Added to the instructions only when the estimate is switched on.
ESTIMATE_RULES = """

The AI estimate (estimate_hidden_sources). Call it once per run, before you judge any channel's efficiency:
- Use the range, not only the single number. If a decision changes between the low and high end, recommend a test.
- Sales that started with AI but were recorded as Google flatter Google's numbers. Use part_of_channel to work out what Google's CPA and ROAS look like without them.
- When the estimate and survey_share differ, don't assume the survey is the wrong one. Give both and say the truth could be either.
- It is an average over the whole period. Don't present it as this week's share.
- google_cost.rose_40_percent decides your 40% cost rule for Google, because Google's reported CPA can look flat while AI-started sales hide a rise. If it is true, trim Google 15 to 30% now and recommend a test, even if its ROAS is above target and its reported CPA is flat. If it is false, don't cut Google for rising cost unless its reported CPA breaks the 40% rule by itself. Its cost_per_sale counts fewer sales than Google's reported CPA, so compare before with now, never with the reported CPA.
- It mostly catches big jumps, around a doubling, and often misses smaller rises. If it is false, say so in the memo in one line.
- If reliable is false, say in the memo that the AI share can't be estimated and why. Don't give a number of your own. google_cost still applies.
- Say "started with AI", never "caused by AI"."""


def _block(b) -> dict:
    """SDK content block -> plain dict we can store and send back."""
    if b.type == "text":
        return {"type": "text", "text": b.text}
    if b.type == "tool_use":
        return {"type": "tool_use", "id": b.id, "name": b.name, "input": b.input}
    return {"type": b.type}


def run_loop(client, box: ToolBox, model: str, max_tool_calls: int, kickoff: str) -> list[dict]:
    """Run until write_memo succeeds. Returns the trace."""
    messages = [{"role": "user", "content": kickoff}]
    trace, calls = [], 0
    box.tokens = {"input": 0, "output": 0}
    system = SYSTEM + (ESTIMATE_RULES if box.ai_estimate is not None else "")
    forced = False
    while box.memo is None:
        # No forced tool_choice: it isn't allowed alongside extended thinking.
        # Past the step cap we nudge in text and give it a few more turns.
        resp = client.messages.create(model=model, max_tokens=8000, system=system,
                                      tools=box.tools, messages=messages)
        if usage := getattr(resp, "usage", None):
            box.tokens["input"] += usage.input_tokens
            box.tokens["output"] += usage.output_tokens
        # Send the assistant turn back exactly as returned. Thinking blocks carry
        # a signature the API checks, so they must not be rebuilt or stripped.
        messages.append({"role": "assistant", "content": resp.content})
        blocks = [_block(b) for b in resp.content]

        thought = " ".join(b["text"] for b in blocks if b["type"] == "text").strip()
        uses = [b for b in blocks if b["type"] == "tool_use"]
        if not uses:
            if forced:
                raise RuntimeError("Model did not write the memo when required.")
            messages.append({"role": "user", "content": "Keep going with your tools. Finish with write_memo."})
            continue

        results = []
        for u in uses:
            calls += 1
            t0 = time.time()
            out = box.call(u["name"], u["input"])
            text = json.dumps(out, default=str)
            trace.append({"step": calls, "tool": u["name"], "input": u["input"], "thought": thought,
                          "result_preview": text[:500], "ok": "error" not in out,
                          "ms": int((time.time() - t0) * 1000)})
            thought = ""
            results.append({"type": "tool_result", "tool_use_id": u["id"], "content": text})
        messages.append({"role": "user", "content": results})

        if box.memo is None and calls >= max_tool_calls and not forced:
            forced = True
            messages[-1]["content"].append(
                {"type": "text", "text": f"Step cap of {max_tool_calls} reached. Write the memo now with what you have."})
        if forced and calls > max_tool_calls + 3:
            raise RuntimeError("Model failed to write a valid memo after the step cap.")
    return trace
