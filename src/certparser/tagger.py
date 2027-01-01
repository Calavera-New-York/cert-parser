"""A span tagger: the fast alternative to the generative extractor.

An encoder reads the report text once and marks, for every field, which
stretches of text are that field's value. It can only return text that is on
the page, and it takes milliseconds. It does not produce `additional`.

Each field has its own begin/inside/outside decision per token, so one stretch
of text can belong to two fields (a treatment sentence inside the comments).
`origin` is not printed as such, so it is a whole-document decision.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .schema import LIST_FIELDS, ordered

SPAN_FIELDS = [
    "lab", "report_type", "report_number", "report_date", "identification", "variety",
    "shape_cut", "measurements", "carat_weight", "color_grade", "color_origin", "color_distribution",
    "clarity_grade", "cut_grade", "polish", "symmetry", "fluorescence",
    "table_pct", "depth_pct", "crown_angle", "crown_height", "pavilion_angle", "pavilion_depth",
    "star_length", "lower_half", "girdle", "girdle_pct", "culet",
    "clarity_characteristics", "inscriptions", "comments",
    "growth_method", "treatment", "geographic_origin",
]
ORIGINS = [None, "natural", "lab-grown"]
O, B, I, IGNORE = 0, 1, 2, -100

# A word that, earlier on the same line, says an occurrence belongs to the field.
HINTS = {
    "report_number": r"report|number|\bno\b|certificate|#", "report_date": r"date|issued",
    "shape_cut": r"shape|cut", "measurements": r"measurement", "carat_weight": r"carat|weight",
    "color_grade": r"colou?r", "clarity_grade": r"clarity", "cut_grade": r"\bcut\b", "polish": r"polish",
    "symmetry": r"symmetry", "fluorescence": r"fluorescence", "table_pct": r"table", "depth_pct": r"depth",
    "crown_angle": r"crown", "crown_height": r"crown", "pavilion_angle": r"pavilion", "pavilion_depth": r"pavilion",
    "star_length": r"star", "lower_half": r"lower", "girdle": r"girdle", "girdle_pct": r"girdle", "culet": r"culet",
    "identification": r"identification|species|description|gemstone|conclusion", "variety": r"variety|identification|gemstone",
    "treatment": r"treatment|comment", "geographic_origin": r"origin", "color_origin": r"origin",
    "color_distribution": r"distribution",
}
_GAP = r"(?:\s*\|\s*|\s+)"  # words of one value may sit on two lines or in two row segments


def _word(w: str) -> str:
    pat = re.escape(w)
    if w[0].isalnum():
        pat = r"(?<![A-Za-z0-9])" + pat
    if w[-1].isalnum():
        pat += r"(?![A-Za-z0-9])"
    return pat


MAX_GAP_CHARS = 160  # how far apart two pieces of one value may be printed


def occurrences(value: str, text: str) -> list[list[tuple[int, int]]]:
    """Where `value` is printed in `text`, ignoring case and layout.

    Each occurrence is a list of pieces: one when the value is printed in one
    stretch, several when other text sits between its words (a diagram label
    split over rows, a sentence interrupted by a neighbouring column).
    """
    words = value.split()
    if not words:
        return []
    whole = [[m.span()] for m in re.finditer(_GAP.join(_word(w) for w in words), text, re.I)]
    if whole:
        return whole
    found, taken = [], -1
    for first in re.finditer(_word(words[0]), text, re.I):
        if first.start() < taken:
            continue
        pieces, i, end = [list(first.span())], 1, first.end()
        while i < len(words):
            near = re.compile(_GAP + _word(words[i]), re.I).match(text, end)
            if near:
                pieces[-1][1] = end = near.end()
            else:
                far = re.compile(_word(words[i]), re.I).search(text, end, end + MAX_GAP_CHARS)
                if not far:
                    break
                pieces.append(list(far.span()))
                end = far.end()
            i += 1
        if i == len(words):
            found.append([tuple(x) for x in pieces])
            taken = end
    return found


def _find(field: str, value: str, text: str):
    occ = occurrences(value, text)
    if not occ and field == "girdle":  # ranges are labeled "thin to thick" where a diagram prints the two words apart
        occ = occurrences(re.sub(r"\bto\b", " ", value), text)
    return occ


def align(fields: dict, text: str) -> tuple[dict, dict, list]:
    """Tie each labeled value to its place(s) in the text.

    Returns (positive occurrences, occurrences to leave out of the loss, fields
    that could not be tied), the first two as {field: [occurrence, ...]}.
    """
    values: dict[str, list[str]] = {}
    for f in SPAN_FIELDS:
        v = fields.get(f)
        if isinstance(v, str):
            values[f] = [v]
        elif isinstance(v, list):
            values[f] = [x for x in v if isinstance(x, str)]
    owners: dict[str, set] = {}
    for f, vs in values.items():
        for v in vs:
            owners.setdefault(" ".join(v.lower().split()), set()).add(f)
    pos, skip, lost = {}, {}, []
    for f, vs in values.items():
        for v in vs:
            occ = _find(f, v, text)
            if not occ:
                lost.append(f)
                continue
            shared = len(owners[" ".join(v.lower().split())]) > 1
            if len(occ) == 1 or f in LIST_FIELDS or f == "lab":
                pos.setdefault(f, []).extend(occ)
                continue
            hint = HINTS.get(f)
            hinted = [o for o in occ if hint and re.search(hint, text[text.rfind("\n", 0, o[0][0]) + 1:o[0][0]], re.I)]
            if hinted:
                pos.setdefault(f, []).extend(hinted)
                if not shared:  # other copies are probably this field too, but unproven
                    skip.setdefault(f, []).extend(o for o in occ if o not in hinted)
            elif shared:
                skip.setdefault(f, []).extend(occ)
            else:
                pos.setdefault(f, []).extend(occ)
    return pos, skip, lost


def token_labels(offsets, pos: dict, skip: dict, lost: list) -> list[list[int]]:
    """Per token, per field: O, B, I or IGNORE. B opens a value; I continues it, also after a gap."""
    n = len(offsets)
    out = [[O] * len(SPAN_FIELDS) for _ in range(n)]
    for fi, f in enumerate(SPAN_FIELDS):
        if f in lost:  # the value is somewhere we could not find: teach nothing about this field here
            for t in range(n):
                out[t][fi] = IGNORE
            continue
        for occs, is_pos in ((skip.get(f, []), False), (pos.get(f, []), True)):
            for occ in occs:
                first = True
                for a, b in occ:
                    for t, (s, e) in enumerate(offsets):
                        if e <= a or s >= b or s == e:
                            continue
                        out[t][fi] = (B if first else I) if is_pos else IGNORE
                        first = False
    for t, (s, e) in enumerate(offsets):
        if s == e:  # special tokens
            out[t] = [IGNORE] * len(SPAN_FIELDS)
    return out


_TERM = r"(?:(?:extremely|very|slightly)\s+)?(?:thin|thick)|medium"


def _girdle(value: str) -> str:
    """Two thickness terms printed apart on a diagram are a range."""
    if re.search(r"\bto\b|-", value, re.I):
        return value
    m = re.fullmatch(rf"({_TERM})\s+({_TERM})(\s*\(.*\))?", value.strip(), re.I)
    return f"{m.group(1)} to {m.group(2)}{' ' + m.group(3).strip() if m.group(3) else ''}" if m else value


MAX_GAP_TOKENS = 60


def _value(text: str, a: int, b: int) -> str:
    return re.sub(r"\s*\|\s*|\s+", " ", text[a:b]).strip()


def _whole_words(text: str, pieces: list) -> list:
    """Widen each piece to the words and numbers it cuts through; join pieces that then touch."""
    out: list = []
    for a, b in sorted(map(tuple, pieces)):
        while a < b and text[a] in " \n|":  # a token's span can start with the space before it
            a += 1
        while b > a and text[b - 1] in " \n|":
            b -= 1
        if a == b:
            continue
        while a > 0 and (text[a - 1].isalnum() or text[a - 1] == "." and text[a].isdigit()
                         and a > 1 and text[a - 2].isdigit()):
            a -= 1
        while b < len(text) and (text[b].isalnum() and text[b - 1].isalnum()
                                 or text[b] == "." and text[b - 1].isdigit()
                                 and text[b + 1:b + 2].isdigit()
                                 or text[b].isdigit() and text[b - 1] == "."):
            b += 1
        if out and not text[out[-1][1]:a].strip():
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _join(text: str, pieces: list, keep_repeats: bool = False) -> str:
    """The pieces in reading order, leaving out one that only repeats the words just before it."""
    parts: list[str] = []
    for a, b in pieces:
        v = _value(text, a, b)
        if v and (keep_repeats or not f" {' '.join(parts)}".lower().endswith(" " + v.lower())):
            parts.append(v)
    return " ".join(parts).strip()


def decode(text: str, offsets, probs, origin: str | None, min_score: float = 0.5,
           scores: dict | None = None) -> dict:
    """Turn per-token, per-field probabilities (tokens x fields x 3) into fields.

    If `scores` is given it is filled with how sure the tagger is of each field it
    returns: the lowest probability among the tokens of the value (for a list, of
    its least certain entry).
    """
    fields: dict = {}
    for fi, f in enumerate(SPAN_FIELDS):
        spans, cur, last = [], None, -10**9  # a span is [pieces, scores]
        for t, (s, e) in enumerate(offsets):
            if s == e:
                continue
            p = probs[t][fi]
            tag = max(range(3), key=lambda k: p[k])
            if tag == O:
                continue
            if tag == B or cur is None or t - last > MAX_GAP_TOKENS:
                cur = [[[s, e]], [p[tag]]]
                spans.append(cur)
            elif t - last == 1 or not text[cur[0][-1][1]:s].strip(" \n|") and t - last <= 2:
                cur[0][-1][1] = e
                cur[1].append(p[tag])
            else:
                cur[0].append([s, e])
                cur[1].append(p[tag])
            last = t
        found: dict[str, list] = {}  # canonical text -> [printed text, total score, first position]
        for pieces, ps in spans:
            v = _join(text, _whole_words(text, pieces), keep_repeats=f == "girdle")
            score = min(ps)
            if not v or score < min_score:
                continue
            if f == "girdle":
                v = _girdle(v)
            key = v.lower()
            if key in found:
                found[key][1] += score
                found[key][3] = max(found[key][3], score)
            else:
                found[key] = [v, score, pieces[0][0], score]
        if not found:
            continue
        if f in LIST_FIELDS:
            fields[f] = [x[0] for x in sorted(found.values(), key=lambda x: x[2])]
            sure = min(x[3] for x in found.values())
        else:
            best = max(found.values(), key=lambda x: x[1])
            fields[f], sure = best[0], best[3]
        if scores is not None:
            scores[f] = sure
    if origin:
        fields["origin"] = origin
    return ordered(fields)


class Tagger:
    """Load a trained tagger and extract fields from report text."""

    def __init__(self, path: str | Path, device: str | None = None):
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.torch = torch
        path = Path(path)
        cfg = json.loads((path / "tagger.json").read_text())
        self.max_tokens = cfg["max_tokens"]
        self.device = device or ("mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(path)
        self.net = Net(AutoModel.from_pretrained(path / "encoder"))
        self.net.heads.load_state_dict(torch.load(path / "heads.pt", map_location="cpu"))
        self.net.to(self.device).eval()

    def extract(self, text: str) -> dict:
        return self.extract_scored(text)[0]

    def extract_scored(self, text: str) -> tuple[dict, dict]:
        """The fields, and for each one how sure the tagger is of it (0 to 1)."""
        torch = self.torch
        enc = self.tok(text, return_offsets_mapping=True, truncation=True, max_length=self.max_tokens, return_tensors="pt")
        offsets = [tuple(o) for o in enc.pop("offset_mapping")[0].tolist()]
        with torch.no_grad():
            tags, origin = self.net(enc["input_ids"].to(self.device), enc["attention_mask"].to(self.device))
        probs = tags[0].softmax(-1).cpu().tolist()
        scores: dict = {}
        origins = origin[0].softmax(-1).cpu().tolist()
        best = max(range(len(ORIGINS)), key=lambda k: origins[k])
        fields = decode(text, offsets, probs, ORIGINS[best], scores=scores)
        scores["origin"] = origins[best]
        return fields, scores


def Net(encoder):
    """Encoder with a per-field tagging head and a whole-document origin head."""
    import torch

    class _Net(torch.nn.Module):
        def __init__(self, enc):
            super().__init__()
            self.encoder = enc
            h = enc.config.hidden_size
            self.heads = torch.nn.ModuleDict({
                "tags": torch.nn.Linear(h, len(SPAN_FIELDS) * 3),
                "origin": torch.nn.Linear(h, len(ORIGINS)),
            })

        def forward(self, input_ids, attention_mask):
            hid = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
            tags = self.heads["tags"](hid).view(hid.shape[0], hid.shape[1], len(SPAN_FIELDS), 3)
            mask = attention_mask.unsqueeze(-1).to(hid.dtype)
            pooled = (hid * mask).sum(1) / mask.sum(1)
            return tags, self.heads["origin"](pooled)

    return _Net(encoder)
