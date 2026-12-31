# certparser

Reads gemological grading reports (GIA, IGI and other labs; PDF or image) and
returns everything they state as structured JSON. It runs entirely on your own
machine with a small fine-tuned language model: no API, no per-document cost.

```
$ certparser report.pdf --model certparser.gguf
{"lab": "GIA", "report_type": "GIA Natural Diamond Dossier", "report_number": "1437038816",
 "report_date": "April 13, 2022", "origin": "natural", "shape_cut": "Round Brilliant",
 "measurements": "3.82 - 3.86 x 2.39 mm", "carat_weight": "0.23 carat", "color_grade": "L",
 "clarity_grade": "VS1", "cut_grade": "Good", "polish": "Very Good", "symmetry": "Good",
 "fluorescence": "Faint", "table_pct": "63%", "depth_pct": "62.2%", "crown_angle": "37.0°",
 "crown_height": "14.0%", "pavilion_angle": "40.8°", "pavilion_depth": "42.5%",
 "star_length": "50%", "lower_half": "80%", "girdle": "medium to very thick (faceted)",
 "girdle_pct": "5.5%", "culet": "none",
 "clarity_characteristics": ["Twinning Wisp", "Indented Natural"],
 "inscriptions": ["GIA 1437038816"],
 "normalized": {"report_date": "2022-04-13", "carat_weight": 0.23, "length_mm": 3.86,
   "width_mm": 3.82, "depth_mm": 2.39, "shape": "round", "color_grade": "L",
   "clarity_grade": "VS1", "cut_grade": "GD", "polish": "VG", "symmetry": "GD",
   "fluorescence_intensity": "faint", "table_pct": 63.0, "depth_pct": 62.2,
   "crown_angle_deg": 37.0, "pavilion_angle_deg": 40.8, "lab_grown": false},
 "meta": {"source": "pdf-text", "unverified": []}}
```

The full field list is in [docs/SCHEMA.md](docs/SCHEMA.md).

## How it works

1. **Read.** A report PDF usually has a real text layer, which is exact, so it
   is used when present. Pictures inside the PDF (proportion diagrams are often
   pasted in as images), scanned reports and JPEGs are read with a local OCR
   model. Sideways and upside-down scans are turned upright; text layers that
   decode to symbol noise are detected and replaced by OCR. The result is the
   page as text, with a label and its value kept on the same line.
2. **Extract.** A small language model, fine-tuned for this one job, turns that
   text into JSON. It is trained to copy what is printed and to leave out what
   is not there.
3. **Normalize.** Plain code turns the copied strings into numbers, ISO dates
   and canonical grade codes (`normalized`). Nothing here is guessed: a value
   that cannot be parsed is left out.
4. **Check.** Every extracted value is looked up in the source text. Any that
   does not occur there is listed under `meta.unverified`, so a caller can
   treat it with suspicion.

## Install

```
pip install "certparser[gguf] @ git+https://github.com/Calavera-New-York/cert-parser"
```

`[gguf]` runs the model with llama.cpp on any machine. On Apple silicon,
`[mlx]` is faster. Then download the model file from the
[releases page](https://github.com/Calavera-New-York/cert-parser/releases)
and point `--model` (or `$CERTPARSER_MODEL`) at it.

## Use

```
certparser report.pdf other.jpg --model certparser.gguf      # one JSON object per line
certparser report.pdf --text                                # just show what the reader sees
certparser report.pdf --no-ocr --model certparser.gguf      # text layer only: much faster
```

```python
from certparser import Parser

parser = Parser("certparser.gguf")        # load once
result = parser.parse("report.pdf")       # path or bytes; PDF, JPEG, PNG
result["normalized"]["carat_weight"]      # 0.23
```

## Accuracy

RESULTS_PLACEHOLDER

## Speed

SPEED_PLACEHOLDER

## Limits

- The model sees text, not the picture. Where inclusions sit on a clarity plot
  is not extracted, only which characteristics the report names.
- OCR is the weak link on scans and on diagrams stored as pictures: a misread
  digit is copied faithfully. `normalized` repairs the common confusions in
  grades (`S12` → `SI2`); it cannot repair a number.
- Trained mostly on GIA and IGI diamond reports, with smaller amounts from
  other labs. Other layouts work to the extent they resemble those; check
  `meta.unverified` and spot-check before relying on a new lab's output.
- A report is a lab's opinion at a date. This tool transcribes it; it does not
  verify it against the lab's records.

## Training your own

Everything used to build the model is in `training/`:

| Step | Script |
|---|---|
| Download reports listed in a manifest | `collect.py` |
| Run the reader over them | `prepare.py` |
| Write labels following [docs/LABELING.md](docs/LABELING.md) | by hand or with a strong vision model |
| Screen labels (schema, grounding in the text) | `validate.py` |
| Multiply the labeled reports with changed values | `augment.py` |
| Build train / valid / test splits | `build_dataset.py` |
| Fine-tune | `python -m mlx_lm lora -c training/config.yaml` |
| Score on held-out reports | `evaluate.py` |

The reference labels were written by a frontier vision model following the
labeling guide, with every value mechanically checked against the source text.
Report files and labels are not part of this repository.

## License

MIT. The base model, Qwen2.5-0.5B-Instruct, is Apache-2.0.
