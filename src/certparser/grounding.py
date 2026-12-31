"""Check extracted values against the text they were extracted from.

The model is trained to copy, so a value that does not occur in the source
text is a warning sign. This is used to screen training labels and to flag
doubtful values at inference time.
"""
from __future__ import annotations

import re

from .schema import LIST_FIELDS

# Fields whose value is a classification or a re-cased title, not a copy.
NOT_COPIED = {"lab", "origin", "growth_method"}
_TOKEN = re.compile(r"\d+(?:[.,]\d+)?|[^\W\d_]+", re.UNICODE)


def _squash(s: str) -> str:
    return re.sub(r"[\s|]+", "", s.lower())


def _tokens(s: str) -> list[str]:
    return _TOKEN.findall(s.lower())


class SourceText:
    def __init__(self, text: str):
        self.squashed = _squash(text)
        self.tokens = set(_tokens(text))

    def support(self, value: str) -> str:
        """"exact" (printed contiguously), "tokens" (every word and number occurs), or "none"."""
        squashed = _squash(value)
        # A very short value ("G") is a substring of almost anything, so it must
        # stand as a word of its own instead.
        if len(squashed) > 3 and squashed in self.squashed:
            return "exact"
        toks = [t for t in _tokens(value) if t != "to"]
        if toks and all(t in self.tokens for t in toks):
            return "tokens"
        return "none"


def ungrounded(fields: dict, text: str) -> list[str]:
    """Paths of extracted values that the source text does not support."""
    src = SourceText(text)
    bad = []
    for key, value in fields.items():
        if key in NOT_COPIED or key == "normalized":
            continue
        if key in LIST_FIELDS:
            bad += [f"{key}[{i}]" for i, v in enumerate(value) if src.support(v) == "none"]
        elif key == "additional":
            bad += [f"additional.{k}" for k, v in value.items() if src.support(v) == "none"]
        elif isinstance(value, str) and src.support(value) == "none":
            bad.append(key)
    return bad
