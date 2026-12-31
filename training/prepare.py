"""Run the reader over downloaded reports: one text file and one preview image each.

    python training/prepare.py --raw data/raw --out data
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))


def work(args: tuple[str, str]) -> tuple[str, str]:
    path, out = Path(args[0]), Path(args[1])
    import pymupdf
    from PIL import Image

    from certparser.reader import read

    try:
        data = path.read_bytes()
        doc = read(data)
        text = doc.to_text()
        (out / "text" / f"{path.stem}.txt").write_text(text)
        if data[:4] == b"%PDF":
            page = pymupdf.open(stream=data, filetype="pdf")[0]
            zoom = 1500 / max(page.rect.width, page.rect.height)
            png = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")
            img = Image.open(io.BytesIO(png))
        else:
            img = Image.open(io.BytesIO(data)).convert("RGB")
            img.thumbnail((1500, 1500))
        img.convert("RGB").save(out / "img" / f"{path.stem}.jpg", quality=80)
        return path.stem, f"{doc.kind} {len(doc.pages)}p {len(text)}c"
    except Exception as e:
        return path.stem, f"ERROR {e}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="data")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", help="file of ids, one per line: read just these, in this order")
    a = ap.parse_args()
    out = Path(a.out)
    (out / "text").mkdir(parents=True, exist_ok=True)
    (out / "img").mkdir(parents=True, exist_ok=True)
    todo = [
        (str(p), str(out))
        for p in sorted(Path(a.raw).iterdir())
        if p.suffix.lower() in {".pdf", ".jpg", ".png", ".webp", ".gif"} and not (out / "text" / f"{p.stem}.txt").exists()
    ]
    if a.only:
        by_id = {Path(t[0]).stem: t for t in todo}
        todo = [by_id[i] for i in Path(a.only).read_text().split() if i in by_id]
    print(len(todo), "to read", flush=True)
    with cf.ProcessPoolExecutor(a.workers) as pool, (out / "prepare.log").open("a") as log:
        for i, (stem, status) in enumerate(pool.map(work, todo, chunksize=4), 1):
            log.write(f"{stem}\t{status}\n")
            log.flush()
            if i % 50 == 0:
                print(i, flush=True)


if __name__ == "__main__":
    main()
