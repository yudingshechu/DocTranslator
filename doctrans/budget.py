"""Chunking: the document is cut into pieces and the model is called once per piece.

Every request is independent (no chat history), so a long book never accumulates in the
context: each call carries only the background rules, the terms that occur in that piece,
a short snippet of the preceding text, and the piece itself.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

DEFAULT_CHUNK = 3000          # source characters per request (UI: "Characters per request")
_CJK = re.compile(r"[　-ヿ㐀-鿿가-힯＀-￯]")


def est_tokens(text: str) -> int:
    """Rough token count without a tokenizer (CJK ≈ 1 token/char, Latin ≈ 3.5 chars/token)."""
    cjk = len(_CJK.findall(text))
    return int(cjk * 1.1 + (len(text) - cjk) / 3.3) + 1


@dataclass
class Plan:
    body_chars: int       # source characters per body request
    label_chars: int      # source characters per figure/table-label request
    terms_per_req: int    # max glossary lines sent with one request
    context_chars: int    # preceding-text snippet for continuity
    sample_chars: int     # document sample for the term-extraction pass

    @staticmethod
    def max_out(src_chars: int, cjk_target: bool) -> int:
        """max_tokens for one request: room for the translation (+ 'thinking' on reasoning models)."""
        want = int(src_chars * (0.9 if cjk_target else 0.45)) + 1000
        return max(2000, min(want * 2, 16_000))

    def describe(self) -> str:
        return (f"Chunking: pieces of ≤ {self.body_chars:,} characters, one request each "
                f"(+ ≤ {self.terms_per_req} glossary terms and {self.context_chars} characters of preceding text)")


def make_plan(s) -> Plan:
    body = max(300, int(s.batch_chars or 0) or DEFAULT_CHUNK)
    return Plan(body_chars=body, label_chars=min(2_500, body), terms_per_req=40,
                context_chars=min(300, body // 5), sample_chars=min(12_000, body * 4))


_SENT_END = re.compile(r"(?<=[.!?;:。！？；…])[\"”’)\]）]*\s+|(?<=[。！？；])")


def split_text(text: str, limit: int) -> list[str]:
    """Split one over-long paragraph into pieces ≤ limit at sentence (then word) boundaries."""
    if len(text) <= limit:
        return [text]
    sents, last = [], 0
    for m in _SENT_END.finditer(text):
        sents.append(text[last:m.end()])
        last = m.end()
    sents.append(text[last:])
    pieces, cur = [], ""
    for snt in sents:
        while len(snt) > limit:                       # a single giant "sentence": cut at a space
            cut = snt.rfind(" ", 0, limit)
            cut = cut if cut > limit // 2 else limit
            if cur:
                pieces.append(cur)
                cur = ""
            pieces.append(snt[:cut])
            snt = snt[cut:]
        if cur and len(cur) + len(snt) > limit:
            pieces.append(cur)
            cur = ""
        cur += snt
    if cur:
        pieces.append(cur)
    return [p for p in pieces if p.strip()]
