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
MODE_ENV = "CERTPARSER_MODE"  # model (default) | tagger | hybrid
TAGGER_ENV = "CERTPARSER_TAGGER"
CONFIDENCE_ENV = "CERTPARSER_HYBRID_CONFIDENCE"
LABS_ENV = "CERTPARSER_HYBRID_LABS"

MODES = ("model", "tagger", "hybrid")
HYBRID_CONFIDENCE = 0.8
HYBRID_LABS = ("GIA", "IGI")
_CORE = ("lab", "report_number", "carat_weight")


class Parser:
    """Loads the model once; call `parse` for each report.

    `mode` picks what turns the text into fields:

    - "model" (default): the generative model, for every report.
    - "tagger": the span tagger, for every report. Many times faster, weaker on
      free-form text, and it never fills `additional`.
    - "hybrid": the tagger first, and the generative model only for reports the
      tagger is not sure of (see `_doubt`). `meta.extractor` says which one
      produced each result.
    """

    def __init__(self, model: str | Path | None = None, backend: str | None = None, ocr: str = "auto",
                 mode: str | None = None, tagger: str | Path | None = None,
                 hybrid_confidence: float | None = None, hybrid_labs=None):
        self.mode = mode or os.environ.get(MODE_ENV) or "model"
        if self.mode not in MODES:
            raise ValueError(f"unknown mode {self.mode!r}: use one of {', '.join(MODES)}")
        self.ocr = ocr
        self.tagger = None
        self._model, self._backend, self._extractor = model or os.environ.get(MODEL_ENV), backend, None
        if self.mode != "tagger" and not self._model:
            raise ValueError(f"no model given: pass model=... or set {MODEL_ENV}")
        if self.mode != "model":
            tagger = tagger or os.environ.get(TAGGER_ENV)
            if not tagger:
                raise ValueError(f"mode {self.mode!r} needs a tagger: pass tagger=... or set {TAGGER_ENV}")
            from .tagger import Tagger

            self.tagger = Tagger(tagger)
        if hybrid_confidence is None:
            hybrid_confidence = float(os.environ.get(CONFIDENCE_ENV) or HYBRID_CONFIDENCE)
        self.hybrid_confidence = hybrid_confidence
        if hybrid_labs is None:
            env = os.environ.get(LABS_ENV)
            hybrid_labs = env.split(",") if env else HYBRID_LABS
        self.hybrid_labs = {lab.strip().upper() for lab in hybrid_labs if lab.strip()}
        if self.mode == "model":
            self.extractor  # load now, as before

    @property
    def extractor(self) -> Extractor:
        """The generative model. In hybrid mode it is loaded at the first report that needs it."""
        if self._extractor is None:
            self._extractor = Extractor(self._model, self._backend)
        return self._extractor

    def _doubt(self, fields: dict, scores: dict, text: str) -> str | None:
        """Why a tagger result should be redone by the generative model, or None to keep it."""
        missing = [k for k in _CORE if not fields.get(k)]
        if missing:
            return f"no {missing[0]}"
        if fields["lab"].upper() not in self.hybrid_labs:
            return "lab not on the tagger list"
        field, score = min(scores.items(), key=lambda kv: kv[1])
        if score < self.hybrid_confidence:
            return f"unsure of {field}"
        if any(malformed(k, v) for k, v in fields.items()):
            return "malformed value"
        if ungrounded(fields, text):
            return "value not in the text"
        return None

    def _extract(self, text: str) -> tuple[dict, dict]:
        """The raw fields, and how they were produced."""
        if self.mode == "model":
            return self.extractor.extract(text), {"extractor": "model"}
        fields, scores = self.tagger.extract_scored(text)
        if self.mode == "tagger":
            return fields, {"extractor": "tagger"}
        why = self._doubt(fields, scores, text)
        if why is None:
            return fields, {"extractor": "tagger"}
        return self.extractor.extract(text), {"extractor": "model", "routed": why}

    def parse(self, source: str | Path | bytes) -> dict:
        doc = reader.read(source, ocr=self.ocr)
        return self.parse_text(doc.to_text(), source_kind=doc.kind)

    def parse_text(self, text: str, source_kind: str = "text") -> dict:
        raw, how = self._extract(text)
        # Keep only schema fields of the right type; a small model can drift.
        fields = ordered({k: v for k, v in raw.items() if not problems({k: v})})
        rejected = [k for k, v in fields.items() if malformed(k, v)]
        fields = {k: v for k, v in fields.items() if k not in rejected}
        result = dict(fields)
        result["normalized"] = normalize(fields)
        result["meta"] = {
            "source": source_kind,
            **how,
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
