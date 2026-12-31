"""Report file in, structured JSON out."""
from __future__ import annotations

import os
from pathlib import Path

from . import reader
from .grounding import ungrounded
from .model import Extractor
from .normalize import normalize
from .schema import malformed, ordered, problems

MODEL_ENV = "CERTPARSER_MODEL"


class Parser:
    """Loads the model once; call `parse` for each report."""

    def __init__(self, model: str | Path | None = None, backend: str | None = None, ocr: str = "auto"):
        model = model or os.environ.get(MODEL_ENV)
        if not model:
            raise ValueError(f"no model given: pass model=... or set {MODEL_ENV}")
        self.extractor = Extractor(model, backend)
        self.ocr = ocr

    def parse(self, source: str | Path | bytes) -> dict:
        doc = reader.read(source, ocr=self.ocr)
        return self.parse_text(doc.to_text(), source_kind=doc.kind)

    def parse_text(self, text: str, source_kind: str = "text") -> dict:
        raw = self.extractor.extract(text)
        # Keep only schema fields of the right type; a small model can drift.
        fields = ordered({k: v for k, v in raw.items() if not problems({k: v})})
        rejected = [k for k, v in fields.items() if malformed(k, v)]
        fields = {k: v for k, v in fields.items() if k not in rejected}
        result = dict(fields)
        result["normalized"] = normalize(fields)
        result["meta"] = {
            "source": source_kind,
            # Values the source text does not contain. The model is trained to
            # copy, so anything listed here deserves a second look.
            "unverified": ungrounded(fields, text),
            # Fields dropped because the value had the wrong shape for the field.
            "rejected": rejected,
        }
        return result


def parse(source: str | Path | bytes, model: str | Path | None = None, **kwargs) -> dict:
    """One-off convenience. For many reports, build a `Parser` and reuse it."""
    return Parser(model, **kwargs).parse(source)
