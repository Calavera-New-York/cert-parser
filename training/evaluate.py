"""Score a model against held-out labels, field by field.

    python training/evaluate.py --model runs/model --data data/dataset/test.jsonl

A field counts as correct when the predicted value equals the label after
collapsing whitespace and case. List fields are compared as sets, `additional`
entry by entry. Reports precision, recall and F1 per field, the share of
reports with every field right, and writes each mismatch to --errors.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from certparser.normalize import normalize  # noqa: E402
from certparser.schema import LIST_FIELDS  # noqa: E402


def canon(v: str) -> str:
    return re.sub(r"\s+", " ", str(v)).strip().lower()


def items(fields: dict) -> set[tuple[str, str]]:
    out = set()
    for key, value in fields.items():
        if key in LIST_FIELDS and isinstance(value, list):
            out |= {(key, canon(v)) for v in value}
        elif key == "additional" and isinstance(value, dict):
            out |= {("additional", canon(k) + "=" + canon(v)) for k, v in value.items()}
        elif isinstance(value, str):
            out.add((key, canon(value)))
    return out


def score(rows: list[dict], predict, errors: str, skip: tuple[str, ...] = ()) -> None:
    """Print the score of `predict(text) -> fields` on `rows`. Fields in `skip` are left out of both sides."""
    tp, fp, fn = defaultdict(int), defaultdict(int), defaultdict(int)
    perfect = 0
    by_lab = defaultdict(lambda: [0, 0])  # lab -> [reports, reports fully right]
    norm = defaultdict(lambda: [0, 0])  # normalized key -> [present in label, equal in prediction]
    t0 = time.time()
    with open(errors, "w") as err:
        for row in rows:
            gold_fields = json.loads(row["messages"][-1]["content"])
            pred_fields = predict(row["messages"][1]["content"])
            gold_fields = {k: v for k, v in gold_fields.items() if k not in skip}
            pred_fields = {k: v for k, v in pred_fields.items() if k not in skip}
            gold, pred = items(gold_fields), items(pred_fields)
            lab = by_lab[gold_fields.get("lab", "?")]
            lab[0] += 1
            lab[1] += gold == pred
            gold_norm, pred_norm = normalize(gold_fields), normalize(pred_fields)
            for k, v in gold_norm.items():
                norm[k][0] += 1
                norm[k][1] += pred_norm.get(k) == v
            for k, _ in gold & pred:
                tp[k] += 1
            for k, _ in pred - gold:
                fp[k] += 1
            for k, _ in gold - pred:
                fn[k] += 1
            if gold == pred:
                perfect += 1
            else:
                err.write(json.dumps({"id": row["id"], "missed": sorted(gold - pred), "wrong": sorted(pred - gold)}, ensure_ascii=False) + "\n")
    print(f"{'field':26}{'n':>6}{'prec':>8}{'recall':>8}{'f1':>8}")
    T = F = N = 0
    for k in sorted(set(tp) | set(fp) | set(fn)):
        p = tp[k] / (tp[k] + fp[k]) if tp[k] + fp[k] else 0
        r = tp[k] / (tp[k] + fn[k]) if tp[k] + fn[k] else 0
        f1 = 2 * p * r / (p + r) if p + r else 0
        print(f"{k:26}{tp[k] + fn[k]:6}{p:8.3f}{r:8.3f}{f1:8.3f}")
        T, F, N = T + tp[k], F + fp[k], N + fn[k]
    p, r = T / (T + F or 1), T / (T + N or 1)
    print(f"{'ALL':26}{T + N:6}{p:8.3f}{r:8.3f}{2 * p * r / (p + r or 1):8.3f}")
    print("\nby lab: " + ", ".join(f"{k} {v[1]}/{v[0]}" for k, v in sorted(by_lab.items())))
    print("normalized values matching the label: " + ", ".join(
        f"{k} {v[1]}/{v[0]}" for k, v in sorted(norm.items())))
    total = [sum(v[i] for v in norm.values()) for i in (0, 1)]
    print(f"normalized overall: {total[1]}/{total[0]} ({total[1] / max(total[0], 1):.1%})")
    print(f"reports with every field right: {perfect}/{len(rows)} ({perfect / len(rows):.1%}); {(time.time() - t0) / len(rows):.2f}s per report")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", default="data/dataset/test.jsonl")
    ap.add_argument("--errors", default="runs/errors.jsonl")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--tagger", action="store_true", help="--model is a span tagger, not a generative model")
    ap.add_argument("--hybrid", metavar="TAGGER", help="tagger first, --model for reports it is unsure of")
    ap.add_argument("--confidence", type=float, help="hybrid: lowest tagger confidence that is kept")
    ap.add_argument("--skip", nargs="*", default=[], help="fields left out of the comparison on both sides")
    a = ap.parse_args()
    routed = None
    if a.hybrid:
        from collections import Counter

        from certparser.parser import Parser

        hybrid, routed = Parser(a.model, mode="hybrid", tagger=a.hybrid, hybrid_confidence=a.confidence), Counter()

        class ex:  # noqa: N801
            @staticmethod
            def extract(text):
                fields, how = hybrid._extract(text)
                routed[how.get("routed", "kept by the tagger")] += 1
                return fields
    elif a.tagger:
        from certparser.tagger import Tagger

        ex = Tagger(a.model)
    else:
        from certparser.model import Extractor

        ex = Extractor(a.model)
    rows = [json.loads(l) for l in open(a.data)][: a.limit]
    score(rows, ex.extract, a.errors, tuple(a.skip))
    if routed:
        kept = routed.pop("kept by the tagger", 0)
        print(f"hybrid: {kept} kept by the tagger, {sum(routed.values())} sent to the model "
              f"({', '.join(f'{k} {n}' for k, n in routed.most_common())})")


if __name__ == "__main__":
    main()
