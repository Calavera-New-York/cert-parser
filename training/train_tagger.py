"""Train the span tagger (the fast extractor) on the same data as the generative model.

    python training/train_tagger.py --data data/dataset --out runs/tagger

Labels are made by tying each labeled value to where it is printed in the
report text; a value that cannot be found is left out of the loss for that
report rather than taught as absent.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from certparser.tagger import IGNORE, ORIGINS, SPAN_FIELDS, Net, align, token_labels  # noqa: E402


def load(path: Path, tok, max_tokens: int) -> list[dict]:
    rows = []
    for line in path.open():
        row = json.loads(line)
        text = row["messages"][1]["content"]
        fields = json.loads(row["messages"][-1]["content"])
        enc = tok(text, return_offsets_mapping=True, truncation=True, max_length=max_tokens)
        offsets = [tuple(o) for o in enc["offset_mapping"]]
        rows.append({
            "ids": enc["input_ids"],
            "tags": token_labels(offsets, *align(fields, text)),
            "origin": ORIGINS.index(fields.get("origin")) if fields.get("origin") in ORIGINS else 0,
        })
    return rows


def batches(rows: list[dict], size: int, pad: int, shuffle: bool):
    order = sorted(range(len(rows)), key=lambda i: len(rows[i]["ids"]))
    groups = [order[i:i + size] for i in range(0, len(order), size)]  # similar lengths together: less padding
    if shuffle:
        random.shuffle(groups)
    for g in groups:
        n = max(len(rows[i]["ids"]) for i in g)
        ids = torch.full((len(g), n), pad)
        mask = torch.zeros((len(g), n), dtype=torch.long)
        tags = torch.full((len(g), n, len(SPAN_FIELDS)), IGNORE)
        for k, i in enumerate(g):
            m = len(rows[i]["ids"])
            ids[k, :m] = torch.tensor(rows[i]["ids"])
            mask[k, :m] = 1
            tags[k, :m] = torch.tensor(rows[i]["tags"])
        yield ids, mask, tags, torch.tensor([rows[i]["origin"] for i in g])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/dataset")
    ap.add_argument("--out", default="runs/tagger")
    ap.add_argument("--base", default="answerdotai/ModernBERT-base")
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    random.seed(a.seed)
    torch.manual_seed(a.seed)
    from transformers import AutoModel, AutoTokenizer

    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(a.base)
    net = Net(AutoModel.from_pretrained(a.base)).to(device)
    data = Path(a.data)
    train, valid = load(data / "train.jsonl", tok, a.max_tokens), load(data / "valid.jsonl", tok, a.max_tokens)
    print(f"{len(train)} training reports, {len(valid)} validation, on {device}", flush=True)

    opt = torch.optim.AdamW([
        {"params": net.encoder.parameters(), "lr": a.lr},
        {"params": net.heads.parameters(), "lr": a.lr * 10},
    ], weight_decay=0.01)
    steps = a.epochs * ((len(train) + a.batch - 1) // a.batch)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=[a.lr, a.lr * 10], total_steps=steps, pct_start=0.06, anneal_strategy="linear")
    weight = torch.tensor([1.0, 3.0, 3.0], device=device)  # values are rare next to everything else

    def loss_of(batch):
        ids, mask, tags, origin = (x.to(device) for x in batch)
        out, org = net(ids, mask)
        return (torch.nn.functional.cross_entropy(out.reshape(-1, 3), tags.reshape(-1), weight=weight, ignore_index=IGNORE)
                + 0.1 * torch.nn.functional.cross_entropy(org, origin))

    out_dir = Path(a.out)
    step, t0 = 0, time.time()
    for epoch in range(a.epochs):
        net.train()
        for batch in batches(train, a.batch, tok.pad_token_id, shuffle=True):
            loss = loss_of(batch)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            step += 1
            if step % 25 == 0:
                print(f"step {step}/{steps} loss {loss.item():.4f} {(time.time() - t0) / step:.2f}s/step", flush=True)
        net.eval()
        with torch.no_grad():
            val = sum(loss_of(b).item() for b in batches(valid, a.batch, tok.pad_token_id, shuffle=False))
        print(f"epoch {epoch + 1} validation loss {val / max(1, (len(valid) + a.batch - 1) // a.batch):.4f}", flush=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        net.encoder.save_pretrained(out_dir / "encoder")
        tok.save_pretrained(out_dir)
        torch.save(net.heads.state_dict(), out_dir / "heads.pt")
        (out_dir / "tagger.json").write_text(json.dumps({"base": a.base, "max_tokens": a.max_tokens, "fields": SPAN_FIELDS}))


if __name__ == "__main__":
    main()
