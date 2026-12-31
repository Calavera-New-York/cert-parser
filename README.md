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
 "meta": {"source": "pdf-text", "unverified": [], "rejected": []}}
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
   treat it with suspicion. A value of the wrong shape for its field (a
   measurement with no numbers in it) is dropped and named in `meta.rejected`.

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

Measured on 99 reports the model never saw in training (49 GIA, 44 IGI,
6 GCAL), against reference labels, 2,442 field values in all.

| | |
|---|---|
| Field values extracted correctly (F1) | **98.9%** (precision 98.9%, recall 98.8%) |
| Normalized values equal to the reference | **99.4%** (1,604 of 1,613) |
| Reports with every single field right | 78 of 99 (GIA 38/49, IGI 39/44, GCAL 1/6) |

Every one of these was 100% on the test set: lab, report number, report type,
date, natural vs laboratory-grown, shape, carat weight, colour grade, clarity
grade, cut grade, polish, symmetry, fluorescence, depth %, crown angle, crown
height, culet, star and lower-half length. Table % was 99.5%.

The fields below were not:

| Field | F1 | Typical miss |
|---|---|---|
| `additional` | 90.0% | an unlabeled extra fact left out or keyed differently |
| `girdle_pct` | 85.7% | wrong diagram number picked (only 14 examples) |
| `girdle` | 94.7% | a range written where the report gives one word, or the reverse |
| `pavilion_angle` | 96.0% | wrong diagram number picked |
| `inscriptions` | 96.3% | part of a multi-part inscription dropped |
| `measurements` | 97.0% | spacing copied differently; rarely a wrong value |
| `pavilion_depth` | 98.3% | wrong diagram number picked |
| `comments` | 98.4% | a sentence left out |

What these numbers do and do not cover:

- They score the model on the text the reader produced. Where OCR misread a
  scanned report, the reference label follows the misread text, so OCR mistakes
  are not counted here. On PDFs with a text layer (most GIA and IGI reports)
  the main panel is exact and this does not arise; on scans and JPEGs it does.
- GCAL certificates are read entirely by OCR and only 60 were labeled. The
  graded values come out right, but the long tail of GCAL-specific fields does
  not yet: only 1 of 6 test certificates was right in every field.
- Labs other than GIA, IGI and GCAL were not in the training data at all.

Reproduce with `python training/evaluate.py --model <model> --data <test.jsonl>`.

## Speed

On an Apple M4 that was running other GPU work at the same time, so treat
these as upper bounds:

- Reading a PDF's text layer: about 0.04 s.
- OCR for pictures inside a text PDF (the default): 3 to 10 s. `--no-ocr`
  skips it; you lose diagram numbers that exist only as pictures.
- OCR for a fully scanned page or a JPEG: 10 to 25 s.
- The model: about 10 s per report with MLX, about 20 s with llama.cpp.

The model is 494M parameters: 0.5 GB as an 8-bit GGUF file, 1 GB in MLX
format.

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

The released model was trained on 627 labeled reports (plus 2,224 value-swapped
variants of them) for 1,250 steps; 99 further reports were held out for the
scores above and 23 for validation. The reference labels were written by a frontier vision model following the
labeling guide, with every value mechanically checked against the source text.
Report files and labels are not part of this repository.

## License

MIT. The base model, Qwen2.5-0.5B-Instruct, is Apache-2.0.
