"""Screen labels: schema, grounding in the source text, and (optionally) agreement
with reference metadata for the same report.

    python training/validate.py --labels data/labels --text data/text [--meta data/manifest.jsonl]

Prints one line per label with a problem and a summary. Exit code 0 always; this
is a report, not a gate.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from certparser.grounding import ungrounded  # noqa: E402
from certparser.normalize import normalize  # noqa: E402
from certparser.schema import problems  # noqa: E402


def check(label: dict, text: str) -> list[str]:
    fields = {k: v for k, v in label.items() if not k.startswith("_")}
    if fields.get("lab") is None:
        return []
    return problems(fields) + [f"not in text: {p}" for p in ungrounded(fields, text)]


def against_meta(label: dict, meta: dict) -> list[str]:
    n = normalize(label)
    out = []
    if "carat_weight" in n and meta.get("carats") and abs(n["carat_weight"] - meta["carats"]) > 0.011:
        out.append(f"carat {n['carat_weight']} vs {meta['carats']}")
    if "clarity_grade" in n and meta.get("clarity") and n["clarity_grade"] != str(meta["clarity"]).upper():
        out.append(f"clarity {n['clarity_grade']} vs {meta['clarity']}")
    if len(n.get("color_grade", "")) == 1 and len(str(meta.get("color", ""))) == 1 and n["color_grade"] != meta["color"]:
        out.append(f"color {n['color_grade']} vs {meta['color']}")
    for key, mkey in [("table_pct", "tablePct"), ("depth_pct", "depthPct")]:
        if key in n and meta.get(mkey) and abs(n[key] - meta[mkey]) > 0.11:
            out.append(f"{key} {n[key]} vs {meta[mkey]}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default="data/labels")
    ap.add_argument("--text", default="data/text")
    ap.add_argument("--meta")
    ap.add_argument("--meta-id-field", default="id")
    a = ap.parse_args()
    meta = {}
    if a.meta:
        for line in open(a.meta):
            row = json.loads(line)
            meta[str(row[a.meta_id_field])] = row
    counts = Counter()
    for path in sorted(Path(a.labels).glob("*.json")):
        counts["labels"] += 1
        try:
            label = json.loads(path.read_text())
        except json.JSONDecodeError as e:
            print(f"{path.stem}\tinvalid JSON: {e}")
            counts["invalid"] += 1
            continue
        text_path = Path(a.text) / f"{path.stem}.txt"
        issues = check(label, text_path.read_text()) if text_path.exists() else ["no text file"]
        soft = against_meta(label, meta[path.stem]) if path.stem in meta else []
        if issues:
            counts["with problems"] += 1
        if soft:
            counts["differs from metadata"] += 1
        if issues or soft:
            print(f"{path.stem}\t{'; '.join(issues + ['meta: ' + s for s in soft])}")
    print(dict(counts))


if __name__ == "__main__":
    main()
