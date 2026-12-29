"""Version 6: Claude as the answer sorter, with a stand-in so no key is needed."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hidden_source.grade import grade_sorter  # noqa: E402
from hidden_source.sorter import read_reply  # noqa: E402

TYPED = ROOT / "hidden_source" / "data" / "typed"


class FakeClaude:
    def __init__(self):
        self.messages, self.sent = self, []

    def create(self, **kw):
        self.sent.append(kw["messages"][0]["content"])
        lines = [f"{line.partition(':')[0]}: ai" for line in self.sent[-1].splitlines()]
        return NS(content=[NS(type="text", text="\n".join(lines))], usage=NS(input_tokens=10, output_tokens=5))


def test_a_bad_reply_never_invents_a_source():
    assert read_reply("1: ai\n2: tiktok\nhello\n9: google", 3) == ["ai", "unsorted", "unsorted"]


def test_every_answer_is_sorted_and_the_key_stays_home():
    typed = pd.DataFrame({"typed": [f"answer {i}" for i in range(95)], "meaning": ["ai"] * 50 + ["vague"] * 45})
    claude = FakeClaude()
    table, tokens = grade_sorter(claude, typed, repeats=2)
    assert len(claude.sent) == 6 and tokens == {"input": 60, "output": 30}
    assert (table["claude_2"] == table["right"]).sum() == 50
    assert not any("vague" in text for text in claude.sent)


def test_the_new_answers_are_new():
    from hidden_source.generate import TYPED as OLD
    answers = pd.read_csv(TYPED / "answers.csv", keep_default_na=False)
    old = {t.lower() for texts in OLD.values() for t in texts}
    print(sorted(set(answers["typed"].str.lower()) & old))
    assert "meaning" not in answers and answers["typed"].is_unique
    assert not set(answers["typed"].str.lower()) & old
