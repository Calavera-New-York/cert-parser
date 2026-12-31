"""Typed, canonical values computed from the extracted fields.

Plain rules, no model: a value that cannot be parsed with confidence is left
out rather than guessed.
"""
from __future__ import annotations

import re
from datetime import date

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_NUM = r"\d+(?:[.,]\d+)?"


def _num(text: str | None) -> float | None:
    m = re.search(_NUM, text or "")
    return float(m.group().replace(",", ".")) if m else None


def _iso(y: int, m: int, d: int) -> str | None:
    if y < 100:
        y += 2000 if y < 70 else 1900
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def parse_date(text: str | None) -> str | None:
    if not text:
        return None
    t = text.strip().lower()
    if m := re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", t):
        return _iso(int(m[1]), int(m[2]), int(m[3]))
    if m := re.search(r"([a-z]{3})[a-z]*\.?\s*(\d{1,2})(?:st|nd|rd|th)?\s*,?\s*(\d{4})", t):
        if m[1] in _MONTHS:
            return _iso(int(m[3]), _MONTHS[m[1]], int(m[2]))
    if m := re.search(r"(\d{1,2})(?:st|nd|rd|th)?[\s\-./]*([a-z]{3})[a-z]*\.?[\s\-./,]*(\d{2,4})", t):
        if m[2] in _MONTHS:
            return _iso(int(m[3]), _MONTHS[m[2]], int(m[1]))
    if m := re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})", t):
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        if a > 12 >= b:
            return _iso(y, b, a)
        if b > 12 >= a:
            return _iso(y, a, b)
        if a == b:
            return _iso(y, a, b)
    return None  # day/month order cannot be told apart: do not guess


def parse_measurements(text: str | None) -> dict:
    nums = [float(n.replace(",", ".")) for n in re.findall(_NUM, text or "")]
    nums = [n for n in nums if 0 < n < 200]
    out = {}
    if len(nums) >= 2:
        out["length_mm"], out["width_mm"] = max(nums[0], nums[1]), min(nums[0], nums[1])
    if len(nums) >= 3:
        out["depth_mm"] = nums[2]
    return out


_SHAPES = [
    (r"heart", "heart"), (r"pear", "pear"), (r"marquise", "marquise"), (r"oval", "oval"),
    (r"asscher|square emerald|cut.cornered square step", "asscher"),
    (r"emerald|cut.cornered rectangular step|octagonal step", "emerald"),
    (r"radiant|cut.cornered (rectangular|square) (modified )?brilliant|cut.cornered .*mixed", "radiant"),
    (r"princess|^(square|rectangular) modified brilliant", "princess"),
    (r"cushion", "cushion"), (r"old european|european", "old european"), (r"old mine", "old mine"),
    (r"rose", "rose"), (r"round", "round"), (r"trilli|triang", "trilliant"), (r"baguette", "baguette"),
    (r"hexag", "hexagonal"), (r"kite", "kite"), (r"shield", "shield"), (r"trapez", "trapezoid"),
    (r"half.?moon", "half moon"), (r"bullet", "bullet"), (r"briolette", "briolette"),
    (r"lozenge", "lozenge"), (r"pentag", "pentagonal"), (r"octag", "octagonal"), (r"square", "square"),
    (r"rectang", "rectangular"),
]


def parse_shape(text: str | None) -> str | None:
    t = re.sub(r"\s+", " ", (text or "").lower()).strip()
    for pattern, name in _SHAPES:
        if re.search(pattern, t):
            return name
    return None


_INTENSITIES = ["fancy vivid", "fancy intense", "fancy deep", "fancy dark", "fancy light", "fancy",
                "very light", "light", "faint"]


def parse_color(text: str | None) -> dict:
    if not text:
        return {}
    t = re.sub(r"\s+", " ", text).strip()
    t = {"1": "I", "0": "O"}.get(t, t)  # a lone digit here is OCR misreading a letter grade
    if m := re.fullmatch(r"([D-Z])\s*(?:-|to|/)\s*([D-Z])(?:\s+range)?", t, re.I):
        return {"color_grade": f"{m[1].upper()}-{m[2].upper()}"}
    if m := re.fullmatch(r"([D-Z])\b[\s,(*]*.*", t):
        if len(t) == 1 or not t[1:2].isalpha():
            return {"color_grade": m[1]}
    low = t.lower()
    for intensity in _INTENSITIES:
        if low.startswith(intensity + " "):
            return {"color_grade": t.title(),
                    "fancy_color": {"intensity": intensity, "hue": low[len(intensity):].strip()}}
    return {"color_grade": t.title()}


_CLARITY = ["FL", "IF", "VVS1", "VVS2", "VS1", "VS2", "SI1", "SI2", "SI3", "I1", "I2", "I3"]


def parse_clarity(text: str | None) -> str | None:
    if not text:
        return None
    t = re.sub(r"[\s\-_]+", "", text).upper()
    # Common OCR confusions between the letters I, L and the digit 1.
    t = {"11": "I1", "12": "I2", "13": "I3", "L1": "I1", "L2": "I2", "L3": "I3",
         "SL1": "SI1", "SL2": "SI2", "S11": "SI1", "S12": "SI2"}.get(t, t)
    if t in _CLARITY:
        return t
    if "INTERNALLYFLAWLESS" in t:
        return "IF"
    if t == "FLAWLESS":
        return "FL"
    if m := re.fullmatch(r"P([123])", t):  # piqué scale
        return "I" + m[1]
    if m := re.match(r"(VVS[12]|VS[12]|SI[123]|I[123]|IF|FL)\b", t):
        return m[1]
    return None


_GRADES = [("ideal", "ID"), ("excellent", "EX"), ("very good", "VG"), ("good", "GD"), ("fair", "FR"), ("poor", "PR")]
_GRADE_CODES = {"ID", "EX", "VG", "GD", "FR", "PR", "G", "F", "P", "EXC"}


def parse_grade(text: str | None) -> str | None:
    if not text:
        return None
    t = re.sub(r"\s+", " ", text).strip()
    up = t.upper()
    if up in _GRADE_CODES:
        return {"G": "GD", "F": "FR", "P": "PR", "EXC": "EX"}.get(up, up)
    low = t.lower()
    for word, code in _GRADES:
        if low.startswith(word):
            return code
    return None


def parse_fluorescence(text: str | None) -> dict:
    if not text:
        return {}
    low = text.lower()
    out = {}
    for words, level in [(("very strong",), "very strong"), (("strong",), "strong"),
                         (("medium", "moderate"), "medium"), (("faint", "slight", "weak", "very slight"), "faint"),
                         (("none", "nil", "inert", "negligible"), "none")]:
        if any(w in low for w in words):
            out["fluorescence_intensity"] = level
            break
    for colour in ["blue", "yellow", "green", "white", "orange", "red", "pink"]:
        if colour in low:
            out["fluorescence_color"] = colour
            break
    return out


_PLAUSIBLE = {
    "table_pct": (20, 100), "depth_pct": (15, 100), "crown_height_pct": (1, 40), "pavilion_depth_pct": (5, 80),
    "star_length_pct": (10, 100), "lower_half_pct": (20, 100), "girdle_pct": (0, 20),
    "crown_angle_deg": (5, 70), "pavilion_angle_deg": (10, 70),
}


def normalize(fields: dict) -> dict:
    """Build the `normalized` object from extracted fields."""
    out: dict = {}

    def put(key, value):
        if value is not None:
            out[key] = value

    put("report_date", parse_date(fields.get("report_date")))
    put("carat_weight", _num(fields.get("carat_weight")))
    out.update(parse_measurements(fields.get("measurements")))
    put("shape", parse_shape(fields.get("shape_cut")))
    out.update(parse_color(fields.get("color_grade")))
    put("clarity_grade", parse_clarity(fields.get("clarity_grade")))
    for key in ("cut_grade", "polish", "symmetry"):
        put(key, parse_grade(fields.get(key)))
    out.update(parse_fluorescence(fields.get("fluorescence")))
    for src, dst in [("table_pct", "table_pct"), ("depth_pct", "depth_pct"), ("crown_height", "crown_height_pct"),
                     ("pavilion_depth", "pavilion_depth_pct"), ("star_length", "star_length_pct"),
                     ("lower_half", "lower_half_pct"), ("girdle_pct", "girdle_pct"),
                     ("crown_angle", "crown_angle_deg"), ("pavilion_angle", "pavilion_angle_deg")]:
        value = _num(fields.get(src))
        # OCR can drop a decimal point (70.9% read as 709%). A proportion outside
        # any physically possible range is left out rather than passed on.
        low, high = _PLAUSIBLE[dst]
        if value is not None and low <= value <= high:
            out[dst] = value
    if fields.get("origin") in ("natural", "lab-grown"):
        out["lab_grown"] = fields["origin"] == "lab-grown"
    return out
