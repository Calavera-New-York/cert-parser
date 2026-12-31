"""Download report documents listed in a manifest.

The manifest is JSON Lines; each line needs an id and a URL (field names are
configurable). Anything that is not a PDF or an image is skipped and recorded.

    python training/collect.py --manifest data/manifest.jsonl --out data/raw
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import urllib.parse
from pathlib import Path

import requests

MAGIC = [(b"%PDF", "pdf"), (b"\xff\xd8\xff", "jpg"), (b"\x89PNG", "png"), (b"RIFF", "webp"), (b"GIF8", "gif")]
UA = {"User-Agent": "Mozilla/5.0 (compatible; cert-parser)"}


def safe_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", raw.strip())[:80]


def fetch(doc_id: str, url: str, out: Path) -> dict:
    rec = {"id": doc_id, "url": url}
    try:
        url = url.replace("\\", "/")
        parts = urllib.parse.urlsplit(url)
        url = urllib.parse.urlunsplit(parts._replace(path=urllib.parse.quote(parts.path, safe="/%")))
        r = requests.get(url, timeout=(10, 45), headers=UA)
        body = r.content
        ext = next((e for m, e in MAGIC if body[:16].startswith(m)), None)
        if r.status_code != 200 or ext is None or len(body) < 2000:
            return rec | {"status": "skipped", "http": r.status_code, "type": r.headers.get("content-type", "")[:40]}
        (out / f"{doc_id}.{ext}").write_bytes(body)
        return rec | {"status": "ok", "file": f"{doc_id}.{ext}", "bytes": len(body)}
    except Exception as e:  # network errors are data here, not failures
        return rec | {"status": "error", "error": str(e)[:120]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", default="data/raw")
    ap.add_argument("--id-field", default="id")
    ap.add_argument("--url-field", default="url")
    ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    index = out / "index.jsonl"
    done = {json.loads(l)["id"] for l in index.open()} if index.exists() else set()
    todo = {}
    for line in open(a.manifest):
        row = json.loads(line)
        doc_id = safe_id(str(row[a.id_field]))
        if doc_id not in done and row.get(a.url_field):
            todo[doc_id] = row[a.url_field]
    print(f"{len(done)} already fetched, {len(todo)} to fetch")
    with index.open("a") as f, cf.ThreadPoolExecutor(a.workers) as pool:
        for i, rec in enumerate(pool.map(lambda kv: fetch(kv[0], kv[1], out), todo.items()), 1):
            f.write(json.dumps(rec) + "\n")
            f.flush()
            if i % 100 == 0:
                print(i, flush=True)


if __name__ == "__main__":
    main()
