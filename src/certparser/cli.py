"""Command line: certparser REPORT... [--model PATH] [--mode MODE --tagger PATH] [--text]"""
from __future__ import annotations

import argparse
import json
import sys

from . import reader


def main() -> None:
    ap = argparse.ArgumentParser(prog="certparser", description="Read grading reports (PDF or image) into JSON.")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--model", help="model directory (MLX) or .gguf file; default $CERTPARSER_MODEL")
    ap.add_argument("--backend", choices=["gguf", "mlx"])
    ap.add_argument("--mode", choices=["model", "tagger", "hybrid"],
                    help="model: generative model for every report (default). tagger: fast span tagger only. "
                         "hybrid: tagger first, model for reports it is unsure of. Default $CERTPARSER_MODE")
    ap.add_argument("--tagger", help="tagger directory, for --mode tagger or hybrid; default $CERTPARSER_TAGGER")
    ap.add_argument("--no-ocr", action="store_true", help="use only the PDF text layer (much faster)")
    ap.add_argument("--text", action="store_true", help="print the text the reader extracts and stop")
    a = ap.parse_args()
    ocr = "never" if a.no_ocr else "auto"
    if a.text:
        for path in a.files:
            print(reader.read(path, ocr=ocr).to_text())
        return
    from .parser import Parser

    parser = Parser(a.model, a.backend, ocr=ocr, mode=a.mode, tagger=a.tagger)
    for path in a.files:
        result = parser.parse(path)
        result["meta"]["file"] = path
        json.dump(result, sys.stdout, ensure_ascii=False)
        sys.stdout.write("\n")


if __name__ == "__main__":
    main()
