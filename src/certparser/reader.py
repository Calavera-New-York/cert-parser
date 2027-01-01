"""Turn a grading report (PDF or image) into layout-ordered text.

A report PDF from a lab usually carries a real text layer, which is exact, so it
is used whenever it is there. Whatever is only drawn as a picture (a proportion
diagram pasted in as an image, a scanned report, a JPEG) is read with a local
OCR model. Both end up as the same thing: text segments with page positions,
grouped into visual rows so that a label and the value printed to its right
stay on one line.
"""
from __future__ import annotations

import io
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

MAX_PAGES = 4
MIN_FONT_PT = 3.0  # microprint security lines are ~1pt and carry no information
MAX_OCR_SIDE = 3000  # pixels on the long side when a whole page is read by OCR
REGION_DPI = 300     # pictures inside a text PDF are read one by one at this resolution
MAX_REGIONS = 10
_ocr_engine = None


@dataclass
class Segment:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    source: str = "text"  # "text" (PDF text layer) or "ocr"

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class Page:
    width: float
    height: float
    segments: list[Segment] = field(default_factory=list)
    # Text printed sideways (tear-off stubs), stored already turned upright.
    sideways: list[Segment] = field(default_factory=list)

    @staticmethod
    def _rows(segments: list[Segment]) -> list[list[Segment]]:
        rows: list[list[Segment]] = []
        for seg in sorted(segments, key=lambda s: (s.cy, s.x0)):
            for row in reversed(rows[-6:]):
                ref = row[0]
                if abs(seg.cy - ref.cy) <= 0.45 * min(seg.height, ref.height) + 0.5:
                    row.append(seg)
                    break
            else:
                rows.append([seg])
        for row in rows:
            row.sort(key=lambda s: s.x0)
        rows.sort(key=lambda r: (min(s.cy for s in r), r[0].x0))
        return rows

    @classmethod
    def _render(cls, segments: list[Segment]) -> list[str]:
        out = []
        for row in cls._rows(segments):
            parts = [row[0].text]
            for prev, seg in zip(row, row[1:]):
                gap = seg.x0 - prev.x1
                parts.append(" " if gap < 0.6 * max(prev.height, seg.height) else " | ")
                parts.append(seg.text)
            out.append("".join(parts))
        return out

    def to_text(self) -> str:
        out = self._render(self.segments)
        if self.sideways:
            out += ["--- sideways text ---"] + self._render(self.sideways)
        return "\n".join(out)


@dataclass
class Document:
    pages: list[Page]
    kind: str  # "pdf-text", "pdf-scan" or "image"

    def to_text(self) -> str:
        if len(self.pages) == 1:
            return self.pages[0].to_text()
        return "\n".join(f"=== page {i} ===\n{p.to_text()}" for i, p in enumerate(self.pages, 1))


def _clean(text: str) -> str:
    text = re.sub(r"[.\u2026·]{3,}", " ", text)  # dotted leaders between label and value
    text = "".join(ch for ch in text if ch == " " or ch.isprintable())
    return re.sub(r"\s+", " ", text).strip()


def _engine():
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr import RapidOCR

        # By default the engine shrinks anything over 2000px, which makes the
        # small print on a full page unreadable.
        params = {"Global.log_level": "error", "Global.max_side_len": MAX_OCR_SIDE}
        threads = os.environ.get("CERTPARSER_OCR_THREADS")
        if threads:  # set when running several readers side by side
            params["EngineConfig.onnxruntime.intra_op_num_threads"] = int(threads)
        _ocr_engine = RapidOCR(params=params)
    return _ocr_engine


def _ocr(img, use_cls: bool = True) -> list[Segment]:
    """OCR a PIL image. Segment coordinates are pixels."""
    import numpy as np

    # The engine remembers these switches between calls, so always state all three.
    res = _engine()(np.asarray(img), use_det=True, use_cls=use_cls, use_rec=True)
    out = []
    if res is None or getattr(res, "boxes", None) is None:
        return out
    for box, txt, score in zip(res.boxes, res.txts, res.scores):
        txt = _clean(txt)
        if txt and score >= 0.5:
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
            out.append(Segment(txt, min(xs), min(ys), max(xs), max(ys), "ocr"))
    return out


_LABEL = re.compile(r"(grade|colou?r|clarity|cut|polish|symmetry|fluorescence|weight|culet|girdle)\s*:?$", re.I)


def _right_neighbour(seg: Segment, segs: list[Segment]) -> Segment | None:
    best = None
    for o in segs:
        if o is seg or o.x0 < seg.x1 - 2:
            continue
        if min(seg.y1, o.y1) - max(seg.y0, o.y0) < 0.5 * min(seg.height, o.height):
            continue
        if best is None or o.x0 < best.x0:
            best = o
    return best


def _rescue_values(img, segs: list[Segment]) -> list[Segment]:
    """Read values the text detector skipped.

    Detectors miss a lone character, and the most important lone character on a
    report is a colour grade. For a label with nothing beside it, look in the
    strip between the label and the edge of its column (known from sibling rows)
    for ink taller than a leader dot, and read just that.
    """
    import numpy as np

    labels = [s for s in segs if _LABEL.search(s.text)]
    pairs = [(s, _right_neighbour(s, segs)) for s in labels]
    found = []
    for seg, right in pairs:
        # Column edge: where the values of sibling labels (same left edge) end.
        edges = [r.x1 for s, r in pairs if r is not None and s is not seg and abs(s.x0 - seg.x0) < 0.02 * img.width
                 and r.x0 - s.x1 < 0.5 * img.width]
        if not edges:
            continue
        edge = sorted(edges)[len(edges) // 2]
        if right is not None and right.x0 <= edge:
            continue  # the label already has its value
        x0, x1 = int(seg.x1 + 4), int(min(edge + 8, img.width))
        y0, y1 = int(max(seg.y0 - 4, 0)), int(min(seg.y1 + 4, img.height))
        if x1 - x0 < 20:
            continue
        gray = np.asarray(img.crop((x0, y0, x1, y1)).convert("L")).astype(int)
        dark = gray < (int(gray.min()) + int(np.median(gray))) / 2
        tall = np.where(dark.sum(0) >= 0.3 * (seg.y1 - seg.y0))[0]
        if len(tall) == 0 or gray.min() > 120:
            continue
        # Keep the rightmost cluster of tall ink (values are right-aligned).
        start = tall[-1]
        for a, b in zip(tall[-2::-1], tall[::-1]):
            if b - a > 1.5 * seg.height:
                break
            start = a
        cx0, cx1 = x0 + max(int(start) - 14, 0), x0 + min(int(tall[-1]) + 14, x1 - x0)
        res = _engine()(np.asarray(img.crop((cx0, y0, cx1, y1))), use_det=False, use_cls=False, use_rec=True)
        txt, score = "", 0.0
        if res is not None and getattr(res, "txts", None):
            txt, score = _clean(res.txts[0]), float(res.scores[0])
        if (not txt or score < 0.8 or txt in "1l|") and re.search(r"colou?r", seg.text, re.I):
            # A sans-serif "I" is a bare vertical bar, which recognizers return
            # as nothing. One solid upright stroke beside a colour label is that grade.
            ink = dark[:, int(start):int(tall[-1]) + 1]
            rows = np.where(ink.any(1))[0]
            if len(rows):
                h, w = rows[-1] - rows[0] + 1, ink.shape[1]
                solid = ink[rows[0]:rows[-1] + 1].mean()
                if h >= 0.55 * seg.height and w <= 0.4 * h and solid >= 0.7:
                    txt, score = "I", 1.0
        if txt and score >= 0.8 and len(txt) <= 14:
            found.append(Segment(txt, cx0, seg.y0, cx1, seg.y1, "ocr"))
    return found


def _upside_down(img, segs: list[Segment]) -> bool:
    """Whether a scan is upside down as a whole.

    The engine quietly flips upside-down lines to read them, so the text alone
    does not show it. Re-reading a few long lines as they lie and turned round,
    without that flip, does.
    """
    import numpy as np
    from PIL import Image

    votes = 0
    sample = sorted((s for s in segs if len(s.text) >= 8), key=lambda s: -len(s.text))[:9]
    for s in sample:
        crop = img.crop((int(s.x0), int(s.y0), int(s.x1) + 1, int(s.y1) + 1))
        scores = []
        for c in (crop, crop.transpose(Image.Transpose.ROTATE_180)):
            res = _engine()(np.asarray(c), use_det=False, use_cls=False, use_rec=True)
            scores.append(float(res.scores[0]) if res is not None and getattr(res, "scores", None) else 0.0)
        votes += 1 if scores[1] > scores[0] else -1
    return votes > 0


def _ocr_two_scales(img, segs: list[Segment] | None = None) -> list[Segment]:
    """OCR at full size and again reduced, keeping everything either pass finds.

    Text detectors are sensitive to scale: small print needs the large pass,
    while big or widely spaced lettering is sometimes only found in the small one.
    """
    segs = list(segs) if segs is not None else _ocr(img)
    f = 0.62
    small = img.resize((round(img.width * f), round(img.height * f)))
    for s in _ocr(small):
        seg = Segment(s.text, s.x0 / f, s.y0 / f, s.x1 / f, s.y1 / f, "ocr")
        if not any(_overlaps(seg, t, 0.6) for t in segs):
            segs.append(seg)
    return segs


def _ocr_upright(img) -> tuple[list[Segment], float, float]:
    """OCR a scan whose orientation is unknown. Returns segments in the upright frame and its size."""
    from PIL import Image

    segs = _ocr(img)
    chars = sum(len(s.text) for s in segs) or 1
    tall = sum(len(s.text) for s in segs if len(s.text) >= 4 and s.height > 1.5 * (s.x1 - s.x0))
    if tall > 0.5 * chars:  # lines run up the page: the scan is on its side
        img = img.transpose(Image.Transpose.ROTATE_90)
        segs = _ocr(img)
    if _upside_down(img, segs):
        img = img.transpose(Image.Transpose.ROTATE_180)
        segs = None  # coordinates no longer match: read again
    segs = _ocr_two_scales(img, segs)
    # A lone stroke read as a dash-like glyph is an unread character: let the rescue step look again.
    segs = [s for s in segs if s.text not in ("\u4e00", "\u2014", "-", "_", "|")]
    segs += _rescue_values(img, segs)
    return segs, float(img.width), float(img.height)


def is_garbled(text: str) -> bool:
    """True for text-layer output that is symbol noise.

    Some PDFs embed fonts without a character map, so the text layer decodes to
    punctuation (`!"#"$%&"`) although the page looks fine.
    """
    body = text.replace(" ", "")
    if len(body) < 2:
        return False
    return sum(ch.isalnum() for ch in body) < 0.4 * len(body)


def _overlaps(a: Segment, b: Segment, share: float = 0.3) -> bool:
    ix = min(a.x1, b.x1) - max(a.x0, b.x0)
    iy = min(a.y1, b.y1) - max(a.y0, b.y0)
    if ix <= 0 or iy <= 0:
        return False
    return ix * iy > share * min((a.x1 - a.x0) * (a.y1 - a.y0), (b.x1 - b.x0) * (b.y1 - b.y0))


def _text_layer(page: pymupdf.Page) -> tuple[list[Segment], list[Segment], list[Segment]]:
    """Returns (upright segments, sideways segments turned upright, sideways boxes as printed)."""
    horizontal, turned, printed = [], [], []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = [s for s in line["spans"] if s["size"] >= MIN_FONT_PT]
            text = _clean("".join(s["text"] for s in spans))
            if not text:
                continue
            x0 = min(s["bbox"][0] for s in spans)
            y0 = min(s["bbox"][1] for s in spans)
            x1 = max(s["bbox"][2] for s in spans)
            y1 = max(s["bbox"][3] for s in spans)
            dx, dy = line["dir"]
            if abs(dx) > 0.9:
                horizontal.append(Segment(text, x0, y0, x1, y1))
            elif abs(dy) > 0.9:
                printed.append(Segment(text, x0, y0, x1, y1))
                if dy < 0:  # reads bottom-to-top: turn the page a quarter clockwise
                    turned.append(Segment(text, -y1, x0, -y0, x1))
                else:
                    turned.append(Segment(text, y0, -x1, y1, -x0))
    return horizontal, turned, printed


def _picture_regions(page: pymupdf.Page) -> list[pymupdf.Rect]:
    area = page.rect.width * page.rect.height
    regions = []
    for info in page.get_image_info():
        r = pymupdf.Rect(info["bbox"]) & page.rect
        if r.width >= 50 and r.height >= 30 and r.width * r.height <= 0.5 * area:
            regions.append(r)
    return regions


def _read_pdf_page(page: pymupdf.Page, ocr: str) -> tuple[Page, bool]:
    from PIL import Image

    out = Page(page.rect.width, page.rect.height)
    out.segments, out.sideways, printed = _text_layer(page)
    if not out.segments and out.sideways:  # the whole page is typeset sideways
        out.segments, out.sideways = out.sideways, []
    garbled = [s for s in out.segments if is_garbled(s.text)]
    if len(garbled) >= 4:  # part of the text layer is unreadable: read those parts from the picture
        out.segments = [s for s in out.segments if not is_garbled(s.text)]
        out.sideways = [s for s in out.sideways if not is_garbled(s.text)]
    has_text = sum(len(s.text) for s in out.segments) >= 200
    if ocr == "never":
        return out, has_text
    regions = _picture_regions(page)
    if has_text and len(garbled) < 4 and not regions:
        return out, has_text
    if not has_text or len(garbled) >= 4:
        # A scan, or a text layer that cannot be trusted: read the whole page.
        scale = MAX_OCR_SIDE / max(page.rect.width, page.rect.height)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        segs, w, h = _ocr_upright(img)
        segs = [Segment(s.text, s.x0 / scale, s.y0 / scale, s.x1 / scale, s.y1 / scale, "ocr") for s in segs]
        if not has_text:
            return Page(w / scale, h / scale, segs), False
        keep = out.segments + printed
        out.segments += [s for s in segs if not any(_overlaps(s, t) for t in keep)]
        return out, has_text
    # A normal text PDF: only its pictures need OCR. Each is read on its own, so
    # small diagram lettering is enlarged instead of lost in a full-page pass.
    scale = REGION_DPI / 72
    typed, seen = out.segments + printed, []
    # A picture with typed text lying over it is a background or a panel whose
    # words the text layer already has: nothing to gain from reading it again.
    def typed_inside(r: pymupdf.Rect) -> int:
        return sum(r.contains(pymupdf.Point((t.x0 + t.x1) / 2, t.cy)) for t in typed)

    regions = [r for r in regions if typed_inside(r) < 3]
    regions = sorted(regions, key=lambda r: -r.width * r.height)[:MAX_REGIONS]
    for region in regions:
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=region, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        for s in _ocr(img):
            seg = Segment(s.text, region.x0 + s.x0 / scale, region.y0 + s.y0 / scale,
                          region.x0 + s.x1 / scale, region.y0 + s.y1 / scale, "ocr")
            if any(_overlaps(seg, t) for t in typed):
                continue  # already in the text layer
            # Overlapping pictures must not yield the same text twice. Stacked
            # lines in a small diagram touch, so position alone is not enough.
            if any(t.text == seg.text and _overlaps(seg, t) for t in seen):
                continue
            out.segments.append(seg)
            seen.append(seg)
    return out, has_text


def read(source: str | Path | bytes, ocr: str = "auto") -> Document:
    """Read a report. `ocr`: "auto" (text layer first, OCR for pictures and scans) or "never"."""
    data = Path(source).read_bytes() if not isinstance(source, bytes) else source
    if data[:5] == b"%PDF-" or b"%PDF-" in data[:1024]:
        doc = pymupdf.open(stream=data, filetype="pdf")
        pages, texty = [], False
        for i, page in enumerate(doc):
            if i >= MAX_PAGES:
                break
            if page.rotation:
                page.remove_rotation()
            p, has_text = _read_pdf_page(page, ocr)
            texty = texty or has_text
            pages.append(p)
        return Document(pages, "pdf-text" if texty else "pdf-scan")
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = 400_000_000
    img = Image.open(io.BytesIO(data)).convert("RGB")
    # OCR works best with text around 20-40px tall; very large scans are reduced.
    longest = max(img.size)
    if longest > MAX_OCR_SIDE:
        f = MAX_OCR_SIDE / longest
        img = img.resize((round(img.width * f), round(img.height * f)))
    segs, w, h = _ocr_upright(img)
    return Document([Page(w, h, segs)], "image")
