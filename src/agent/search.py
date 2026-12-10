"""Keyword search over filing text blocks (SPEC-002; no embeddings).

Blocks come from the baseline splitter (`retrieve_evidence._blocks`), so a block index means the same thing for the
baseline and the agent; evidence ids come from `retrieve_evidence.evidence_id` for both.
"""

from __future__ import annotations

import re


def score_blocks(blocks: list[tuple[str, str, int]], terms: list[str]) -> list[tuple[int, int]]:
    """-> [(score, block index)] for blocks matching at least one term, best first (ties: document order).
    The score is the number of case-insensitive literal occurrences of the terms."""
    pats = [re.compile(re.escape(t.strip()), re.IGNORECASE) for t in terms if t.strip()]
    out = []
    for bi, (_kind, text, _off) in enumerate(blocks):
        score = sum(len(p.findall(text)) for p in pats)
        if score:
            out.append((score, bi))
    out.sort(key=lambda x: (-x[0], x[1]))
    return out
