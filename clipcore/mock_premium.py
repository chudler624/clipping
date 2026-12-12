"""Deterministic stand-in for the premium (Sonnet) client: lets the whole pipeline run with no paid calls.
It follows the output contract exactly (valid ids, ranked list, verdicts, rubric with verbatim quotes) but has NO
editorial judgment: it ranks candidates in the order shown. Results from it must never be reported as Sonnet's."""
from __future__ import annotations

import json
import re

from .llm import LLMResult
from .selection import RUBRIC_DIMENSIONS

MODEL = "mock-premium"


class MockPremium:
    def __call__(self, system: str, user: str, schema: "dict | None" = None) -> LLMResult:
        blocks = re.findall(r"\[id (\d+)\][^\n]*\nBEFORE:[^\n]*\nCLIP: ([^\n]*)", user)
        ids = [int(i) for i, _ in blocks]
        clip = {int(i): t for i, t in blocks}
        verdicts = [{"id": i, "gate_pass": True, "gate_failed": "", "score_1_10": 7, "reason": "mock"} for i in ids]
        if "SCREENING ROUND" in user:
            out = {"verdicts": verdicts}
        else:
            m = int(re.search(r"Return exactly (\d+) ranked picks", user).group(1))
            if "hard gate" in system.lower():
                picks = [{"id": i, "rank": r + 1, "title": "mock title", "reason": "mock",
                          "rubric": {d: {"score": 3, "quote": " ".join(clip[i].split()[:4])}
                                     for d in RUBRIC_DIMENSIONS}} for r, i in enumerate(ids[:m])]
                out = {"verdicts": verdicts, "picks": picks}
            else:
                out = {"picks": [{"id": i, "rank": r + 1, "reason": "mock"} for r, i in enumerate(ids[:m])]}
        text = json.dumps(out)
        return LLMResult(text, MODEL, len(user) // 3, len(text) // 3, 0.0, 0.0, {"model": MODEL})
