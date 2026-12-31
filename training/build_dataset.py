"""Pair each label with its source text and write train / valid / test splits.

    python training/build_dataset.py --labels data/labels --text data/text --out data/dataset

The split is by a hash of the report id, so a report never moves between splits
when more labels are added. Labels that fail validation are left out and listed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from certparser.grounding import ungrounded  # noqa: E402
from certparser.prompt import messages, target  # noqa: E402
from certparser.schema import ordered, problems  # noqa: E402


def split_of(doc_id: str) -> str:
    h = int(hashlib.sha1(doc_id.encode()).hexdigest(), 16) % 100
    return "test" if h < 12 else "valid" if h < 16 else "train"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default="data/labels")
    ap.add_argument("--text", default="data/text")
    ap.add_argument("--out", default="data/dataset")
    ap.add_argument("--extra-train", nargs="*", default=[], help="JSONL files of {id, text, label} added to train only")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = {"train": [], "valid": [], "test": []}
    counts = Counter()
    for path in sorted(Path(a.labels).glob("*.json")):
        label = json.loads(path.read_text())
        text_path = Path(a.text) / f"{path.stem}.txt"
        fields = ordered({k: v for k, v in label.items() if not k.startswith("_")})
        if not fields.get("lab") or not text_path.exists():
            counts["skipped: not a report"] += 1
            continue
        text = text_path.read_text()
        if problems(fields) or ungrounded(fields, text):
            counts["skipped: failed validation"] += 1
            print("left out:", path.stem, problems(fields) + ungrounded(fields, text))
            continue
        s = split_of(path.stem)
        rows[s].append({"id": path.stem, "messages": messages(text) + [{"role": "assistant", "content": target(fields)}]})
        counts[s] += 1
    for extra in a.extra_train:
        for line in open(extra):
            r = json.loads(line)
            if split_of(r["id"].split("#")[0]) != "train":
                continue  # never let a variant of a held-out report into training
            rows["train"].append({"id": r["id"], "messages": messages(r["text"]) + [{"role": "assistant", "content": target(r["label"])}]})
            counts["train (extra)"] += 1
    for name, items in rows.items():
        with (out / f"{name}.jsonl").open("w") as f:
            for item in items:
                if name != "test":  # the trainer wants nothing but the messages
                    item = {"messages": item["messages"]}
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(dict(counts))


if __name__ == "__main__":
    main()
