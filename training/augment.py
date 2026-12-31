"""Make extra training examples by changing the values on labeled reports.

Each variant keeps a real report's layout and wording but swaps in different
numbers, dates, report numbers and grades, changing the text and the label
together. The model then cannot succeed by remembering a report; it has to
copy what is in front of it.

    python training/augment.py --labels data/labels --text data/text --out data/augmented.jsonl --per-report 4
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from certparser.grounding import ungrounded  # noqa: E402
from certparser.schema import ordered, problems  # noqa: E402

NUM = re.compile(r"\d+(?:\.\d+)?")
NUMERIC_FIELDS = {  # field -> (low factor, high factor, hard min, hard max)
    "carat_weight": (0.5, 2.0, 0.08, 60), "measurements": (0.7, 1.4, 0.8, 40),
    "table_pct": (0.9, 1.12, 40, 85), "depth_pct": (0.9, 1.12, 35, 85),
    "crown_angle": (0.9, 1.1, 20, 45), "pavilion_angle": (0.97, 1.03, 36, 46),
    "crown_height": (0.8, 1.2, 5, 25), "pavilion_depth": (0.92, 1.08, 20, 60),
    "star_length": (0.8, 1.2, 30, 75), "lower_half": (0.9, 1.1, 55, 95), "girdle_pct": (0.6, 1.6, 1, 12),
}
GRADES = ["Excellent", "Very Good", "Good", "Fair"]
CLARITIES = ["FL", "IF", "VVS1", "VVS2", "VS1", "VS2", "SI1", "SI2", "I1", "I2"]
FLUOR = ["None", "Faint", "Medium", "Strong", "Very Strong", "Medium Blue", "Strong Blue", "Faint Blue"]
COLORS = list("DEFGHIJKLM")
ANCHORED = {  # field -> (label pattern on the row, vocabulary)
    "polish": (r"polish", GRADES), "symmetry": (r"symmetry", GRADES), "cut_grade": (r"\bcut\b", GRADES),
    "clarity_grade": (r"clarity", CLARITIES), "fluorescence": (r"fluorescence", FLUOR),
    "color_grade": (r"colou?r", COLORS),
}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def like(sample: str, word: str) -> str:
    """`word` written in the casing (and spacing) style of `sample`."""
    if sample.isupper():
        word = word.upper()
    elif sample.islower():
        word = word.lower()
    if re.fullmatch(r"[A-Za-z]+ \d", sample) and re.fullmatch(r"[A-Za-z]+\d", word):
        word = word[:-1] + " " + word[-1]
    return word


def new_number(old: str, lo: float, hi: float, vmin: float, vmax: float, rng: random.Random) -> str:
    decimals = len(old.split(".")[1]) if "." in old else 0
    value = min(max(float(old) * rng.uniform(lo, hi), vmin), vmax)
    return f"{value:.{decimals}f}"


def variant(text: str, label: dict, rng: random.Random) -> tuple[str, dict] | None:
    swaps: dict[str, str] = {}  # exact old string -> new string, applied everywhere
    number = label.get("report_number", "")
    if len(number) >= 6 and number.isalnum():
        swaps[number] = "".join(rng.choice("0123456789") if c.isdigit() else c for c in number)
        if swaps[number][0] == "0":
            swaps[number] = "1" + swaps[number][1:]
    for field, (lo, hi, vmin, vmax) in NUMERIC_FIELDS.items():
        for old in NUM.findall(label.get(field, "")):
            if old not in swaps and float(old) > 0:
                swaps[old] = new_number(old, lo, hi, vmin, vmax, rng)
    if m := re.fullmatch(r"([A-Za-z]+) (\d{1,2}), (\d{4})", label.get("report_date", "")):
        month = like(m[1], rng.choice(MONTHS))
        swaps[label["report_date"]] = f"{month} {rng.randint(1, 28):0{len(m[2])}d}, {rng.randint(2005, 2026)}"

    def swap_all(s: str) -> str:
        if not swaps:
            return s
        # Whole tokens only: "58" must not change inside "6.58" or "2158...".
        pattern = "|".join(re.escape(k) for k in sorted(swaps, key=len, reverse=True))
        return re.sub(rf"(?<![\w.])(?:{pattern})(?![\w]|\.\d)", lambda m: swaps[m.group()], s)

    rows = swap_all(text).split("\n")
    label = json.loads(swap_all(json.dumps(label, ensure_ascii=False)))
    for field, (anchor, vocab) in ANCHORED.items():
        old = label.get(field)
        if not old or rng.random() < 0.3:
            continue
        canon = re.sub(r"\s+", "", old).lower()
        if canon not in {re.sub(r"\s+", "", v).lower() for v in vocab}:
            continue  # only swap plain grades; leave fancy colours and odd wordings alone
        new = like(old, rng.choice(vocab))
        value = re.compile(rf"(?<![\w]){re.escape(old)}(?![\w])")
        hits = [i for i, row in enumerate(rows) if re.search(anchor, row, re.I) and value.search(row)]
        if not hits:
            continue
        for i in hits:
            m = re.search(anchor, rows[i], re.I)
            rows[i] = rows[i][: m.end()] + value.sub(new, rows[i][m.end():], count=1)
        label[field] = new
    text = "\n".join(rows)
    label = ordered(label)
    if problems(label) or ungrounded(label, text):
        return None
    return text, label


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default="data/labels")
    ap.add_argument("--text", default="data/text")
    ap.add_argument("--out", default="data/augmented.jsonl")
    ap.add_argument("--per-report", type=int, default=4)
    ap.add_argument("--boost-field", help="reports that have this field get extra variants (to balance a rare layout)")
    ap.add_argument("--boost", type=int, default=0, help="how many extra variants those reports get")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    made = 0
    with open(a.out, "w") as f:
        for path in sorted(Path(a.labels).glob("*.json")):
            label = {k: v for k, v in json.loads(path.read_text()).items() if not k.startswith("_")}
            text_path = Path(a.text) / f"{path.stem}.txt"
            if not label.get("lab") or not text_path.exists():
                continue
            text = text_path.read_text()
            if problems(label) or ungrounded(label, text):
                continue
            count = a.per_report + (a.boost if a.boost_field and a.boost_field in label else 0)
            for k in range(count):
                v = variant(text, label, rng)
                if v and v[0] != text:
                    f.write(json.dumps({"id": f"{path.stem}#{k}", "text": v[0], "label": v[1]}, ensure_ascii=False) + "\n")
                    made += 1
    print(made, "variants")


if __name__ == "__main__":
    main()
