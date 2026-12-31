"""The extracted-field schema: key order, types, and a validator."""
from __future__ import annotations

import re

STRING_FIELDS = [
    "lab", "report_type", "report_number", "report_date", "origin", "identification", "variety",
    "shape_cut", "measurements", "carat_weight", "color_grade", "color_origin", "color_distribution",
    "clarity_grade", "cut_grade", "polish", "symmetry", "fluorescence",
    "table_pct", "depth_pct", "crown_angle", "crown_height", "pavilion_angle", "pavilion_depth",
    "star_length", "lower_half", "girdle", "girdle_pct", "culet",
]
LIST_FIELDS = ["clarity_characteristics", "inscriptions", "comments"]
TAIL_FIELDS = ["growth_method", "treatment", "geographic_origin"]
FIELDS = STRING_FIELDS + LIST_FIELDS + TAIL_FIELDS + ["additional"]
ENUMS = {"origin": {"natural", "lab-grown"}, "growth_method": {"CVD", "HPHT"}}


def problems(obj: object) -> list[str]:
    """Why `obj` is not a valid extraction; empty when it is."""
    if not isinstance(obj, dict):
        return ["not an object"]
    out = []
    for key, value in obj.items():
        if key not in FIELDS:
            out.append(f"unknown key {key!r}")
        elif key in LIST_FIELDS:
            if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
                out.append(f"{key} must be a list of strings")
        elif key == "additional":
            if not isinstance(value, dict) or not all(isinstance(v, str) for v in value.values()):
                out.append("additional must map strings to strings")
        elif not isinstance(value, str) or not value:
            out.append(f"{key} must be a non-empty string")
        elif key in ENUMS and value not in ENUMS[key]:
            out.append(f"{key} must be one of {sorted(ENUMS[key])}")
    return out


def ordered(obj: dict) -> dict:
    """The same object with keys in schema order and empty values dropped."""
    return {k: obj[k] for k in FIELDS if k in obj and obj[k] not in (None, "", [], {})}


_NUMBER = re.compile(r"\d")
_NEEDS_NUMBER = {"carat_weight", "table_pct", "depth_pct", "crown_angle", "crown_height", "pavilion_angle",
                 "pavilion_depth", "star_length", "lower_half", "girdle_pct", "report_date"}
_PERCENT = {"table_pct", "depth_pct", "crown_height", "pavilion_depth", "star_length", "lower_half", "girdle_pct"}
_ANGLE = {"crown_angle", "pavilion_angle"}


def malformed(key: str, value: object) -> bool:
    """True when a value cannot be what its field holds (a measurement with no
    numbers, an angle written as a percentage). Such a value is a model slip."""
    if not isinstance(value, str):
        return False
    if key in _NEEDS_NUMBER and not _NUMBER.search(value):
        return True
    if key == "measurements" and len(re.findall(r"\d+(?:[.,]\d+)?", value)) < 2:
        return True
    if key in _PERCENT and ("°" in value or "mm" in value.lower()):
        return True
    if key in _ANGLE and ("%" in value or "mm" in value.lower()):
        return True
    if key in _PERCENT | _ANGLE and len(value) > 12:
        return True
    return False
