# Labeling guide

How the reference labels for training and evaluation are written. A label is
the JSON object described in [SCHEMA.md](SCHEMA.md) (the extracted fields only,
never `normalized`), written for one report.

The labeler is given two things per report:

- `text/<id>.txt`: the report as the reader sees it. **This is the model's only
  input.** Rows are visual lines; ` | ` separates pieces that sit apart on the
  same line (usually a label and its value, or two columns). A
  `--- sideways text ---` section holds text printed sideways on a stub.
  `=== page N ===` separates pages.
- `img/<id>.jpg`: a picture of the first page, to understand the layout: which
  number in a proportion diagram is which, which value belongs to which label
  when columns interleave, where a section ends.

## The one rule

**Every value in the label must be supported by the text file.** The picture
tells you what a piece of text *is*; it never supplies a value the text does
not contain. If the picture shows a value that is missing from the text, or
the text has it wrong (an OCR slip), do not put the picture's version in the
label. Use what the text has, or leave the field out if the text has nothing
usable, and record the difference in `_notes` (see below).

Exception for obvious OCR misspellings of ordinary words: write the word
correctly (`Polinted` → `Pointed`, `Natuural` → `Natural`). Never "correct"
digits, grades or codes.

## Copying values

- Copy the printed characters, including case, units and symbols:
  `0.93 carat`, `6.26 - 6.30 x 3.82 mm`, `VERY LIGHT BROWN`, `VS 2`, `33.0°`,
  `58%`.
- A value wrapped over several rows is joined with single spaces:
  `SQUARE CUSHION MODIFIED BRILLIANT`.
- Drop label punctuation and leaders. Drop stray glyphs that stand for a logo
  (IGI inscriptions print the lab's logo as an odd character: `Ä LG841689455`
  is labeled `LG841689455`).
- When the same fact is printed more than once (main panel, stub, summary),
  label it once. Prefer the main panel's wording.
- Do not infer. No value from general knowledge, from the file name, or from
  another field. (`origin`, `lab` and `growth_method` are the only classified
  fields; see below.)

- Copy what the text has even when it differs cosmetically from the picture
  (`7.79×9.79× 5.79 mm` stays as it is). Abbreviations are not expanded
  (`THN to ETK, Faceted`).
- A printed label maps to the schema field with the same meaning whatever its
  wording: `Weight` → `carat_weight`, `Color` → `color_grade`, `Clarity` →
  `clarity_grade`, `Total Depth` → `depth_pct`.
- A field printed with no real value (`None` as the whole comments section,
  `Not Applicable`, `N/A`, `-`) is left out. This does not apply to grades
  whose value is the word none (`Fluorescence None`, culet `none`).
- Ignore watermark fragments, barcode and control numbers, and banner
  abbreviations; they are not facts about the stone.
- When most of the text is garbled, label only what the text supports, however
  little, and say so in `_notes`.

- A report number printed masked is copied as printed (`****** 1148`); so is
  an inscription that shows only its last digits.
- OCR sometimes glues a diagram tick mark to a word or number (`Flarge`,
  `+none`, `-59%`): label the word or number without it (`large`, `none`,
  `59%`). The lab's own name misread (`GlA`) is written correctly (`GIA`).

- When the text has only part of a value, or a grade misread by OCR (`S12`
  for SI2, `12` for I2), label exactly what the text has and add a note. The
  model can only copy; turning text into canonical grades is done afterwards
  by code.
- Footnote markers attached to a value are dropped
  (`Fancy Deep Yellow-Brown*` → `Fancy Deep Yellow-Brown`).

## Field notes

- `lab`: short name from the list in SCHEMA.md.
- `report_type`: the title printed on the report, in the report's own words,
  written in title case: `GIA Natural Diamond Dossier`,
  `Laboratory Grown Diamond Report`, `GIA Colored Diamond Report`. Keep a
  printed suffix (`Laboratory-Grown Diamond Report - Dossier`); drop `®` and
  `™`; capitalise both halves of a hyphenated word. If the
  report prints a `Report Type` line (`Grading Report`,
  `Identification and Origin Report`), put that under `additional` as
  `"Report Type"`.
- `origin`: `lab-grown` when the report says laboratory-grown, lab grown,
  man-made, synthetic, CVD or HPHT *grown*; `natural` when it says natural (in
  the title, an identification line, or `Color Origin: Natural` on a diamond
  report). A *diamond* grading report that nowhere says laboratory-grown,
  synthetic or man-made is also `natural`: labs always disclose a grown stone.
  For coloured stones, pearls and jewellery, give `origin` only when the report
  states it.
- `identification`: only when the report prints such a line (`Description`,
  `Identification`, `Species`, `Conclusion`, `Object`, `Item`).
- `color_grade`: the full printed grade: `D`, `Fancy Intense Yellow`,
  `VERY LIGHT BROWN`, `G (Faint Brown)`. For coloured stones, the `Color` line.
- Proportion diagrams print bare numbers around a profile drawing. Assign them
  by position in the picture. Typical layout: table % across the top; total
  depth % at the side; crown angle (°) and crown height (%) at the upper edge;
  pavilion angle (°) and pavilion depth (%) at the lower edge; star length %
  above the crown, lower-half % below the pavilion; girdle thickness % and the
  girdle words at the girdle; culet word at the bottom point. Keep each number
  exactly as the text has it. If the diagram is not in the text, leave these
  fields out even though the picture shows them.
- `girdle`: the girdle description. A diagram that prints two words either side
  of a dash or one above the other (`medium` / `slightly thick (faceted)`)
  means a range: write `medium to slightly thick (faceted)`, keeping the
  printed case of each part. A single description is copied as is.
- `clarity_characteristics`: the names listed under KEY TO SYMBOLS or on a
  `Clarity Characteristics` line, each once, in the order they occur in the text file (row by row). Not the
  sentences about what red and green symbols mean. If the report gives a
  location with each (`Clouds - Bezel, Upper Girdle`), keep it in the entry:
  `Clouds: Bezel, Upper Girdle`.
  An `Identification Features` line (`FEATHER, CRYSTAL`) is the same thing
  under another name and goes here too.
- `inscriptions`: one entry per inscription; split a comma-separated list
  (`GIA 3455727542, LABORATORY-GROWN` is two entries). If the text lost
  part of an inscription that the picture shows, label what the text has.
- `comments`: the remarks in the comments section about this stone, one entry
  per sentence, without the word `Comments:`. Include growth and treatment
  sentences here as well as in their own fields.
- Older reports print `Laser Inscription Registry GIA 1234567890` instead of
  a report-number line: that is an inscription (`GIA 1234567890`), and its
  number is also the `report_number` when no other is printed.
- `growth_method`: `CVD` or `HPHT` only.
- `treatment`: the sentence or phrase about treatment, as printed (a full
  sentence keeps its full stop), when there is one. It is not repeated under
  `additional`. When the treatment wording is part of a longer sentence
  (`... growth process and may include post-growth treatment.`), `treatment`
  is that whole sentence, exactly as it appears in `comments`.
- Coloured-stone reports: `identification` is the `Species` line, `variety`
  the `Variety` line, `color_grade` the `Color` line, `shape_cut` the `Shape`
  line alone. Separately labeled cutting styles go under `additional` with
  their printed labels (`"Cutting Style: Crown"`), as do `Transparency` and
  `Item Description`. Text describing the species in general (mineral,
  hardness, toughness, birthstone) and the standing sentence that origin
  statements are expert opinions are boilerplate: leave them out.
- `additional`: other stated facts about this stone or item, as
  `"Printed Label": "printed value"`. Examples: `"Type": "IIa"`,
  `"Optical Brilliance": "Excellent"`, `"Gemprint ID No.": "GCS1-61145"`,
  `"Report Type": "Grading Report"`. A fact with no printed label gets a short
  descriptive key. Leave `additional` out when empty. Do not put boilerplate
  here.

## Lab-specific conventions

IGI
- Older reports print a main title and a subtitle (`LABORATORY GROWN DIAMOND
  REPORT` above `IGI LABORATORY GROWN DIAMOND IDENTIFICATION REPORT`):
  `report_type` is the main title.
- An inscription printed in words (`LABGROWN IGI LG517285128`) is one entry,
  kept whole.
- A date printed with the issuing city (`ANTWERP, July 30, 2020`) is labeled
  as the date alone; the city is not labeled.
- Combined rows (`Crown Height - Angle | 16.5% - 36.4°`) are split into their
  separate fields.
- `NATURAL FANCY BLACK` as a colour grade is copied whole; `color_origin` is
  only for a separate origin line.

GCAL
- `report_type` is `Lab Grown Diamond` where that is the only printed title,
  and the banner (`Guaranteed Lab Grown Diamond Grading Certificate`) on the
  older three-panel layout. `identification` is given only where
  `LAB GROWN DIAMOND` is printed as its own line apart from the title.
- `Physical Symmetry` or `External Symmetry` is `symmetry`. `Optical
  Brilliance`, `Optical Symmetry`, `Gemprint ID No.`, `Mfr Stone No.`,
  `Country of Origin` and `Type` go under `additional`.
- The diagram's culet percentage goes under `additional` as `"Culet %"`. Its
  millimetre values are not labeled. Where a table row and the diagram both
  give table or depth, use the table row.
- A `Clarity Characteristics and Locations` table gives one entry per row:
  `Clouds: Table, Crown Step`.
- `GCAL Logo & "LG330660223"` is the inscription `LG330660223`; quoted
  inscriptions joined by `&` are separate entries without the quotes.

GSI
- Coloured-stone reports print one `Identification` line. A single name
  (`Natural Spinel`) is `identification`. Two names joined by a slash
  (`Natural Tanzanite / Natural Zoisite`) are variety then species: `variety`
  is the first (`Natural Tanzanite`), `identification` the second (`Natural
  Zoisite`), each copied as printed. `origin` is `natural` when the line says
  Natural.
- `Item` and `Transparency` go under `additional`. `Weight` is
  `carat_weight` (`0.65 ct(s)`). `COMMENTS: None` is not labeled.
- `report_type` is the printed title: `Gemological Report`, or `Gemstone
  Report` on the older undated layout. `lab` is `GSI`.
- The older layout prints `Gemstone` in place of `Identification`
  (`Natural Sapphire / Corundum`): the same slash rule applies, each name as
  printed. Its `DESCRIPTION` sentence goes under `additional` with that key,
  and its `TREATMENT(S)` line is `treatment`.
- A comment that a stone of this kind is commonly treated and that treatment
  cannot be determined is the report's treatment statement: it is a `comments`
  entry and also `treatment`. Where a separate treatment line gives its own
  answer (`N/A`), such comments stay in `comments` only. `Treatment : See
  Comments` is a pointer, not a value; `N/A` and `None` are not labeled.
- Stray characters beside the shape or weight rows come from the stone
  photograph and are ignored.

ALGT
- `report_type` is `ALGT Colored Stone Identification Report`. `Species` is
  `identification`, `Variety` is `variety`, each copied whole. `Shape &
  Cutting Style` is one line and is `shape_cut` whole (`Oval, Mixed Cut`).
- `Origin` under the additional grading characteristics is
  `geographic_origin`. `Transparency` and `Optical Effect` go under
  `additional`. The `MAIN PROPERTIES OF` panel is boilerplate.
- A treatment or heating sentence is `treatment` and also stays in
  `comments`.
- Reports covering two stones: `carat_weight` is the printed total;
  `Measurements1` and `Measurements2` go under `additional`.

Other labs
- With no specific section, apply the general rules. `lab` is the name or
  abbreviation the report itself prints. Where OCR has visibly scrambled a
  value (digits out of order, noise in place of a word), leave the field out.

## `_notes`

Optional list of short strings for the label reviewer; it is removed before
training. Use it when the picture and the text disagree (`"image: clarity I1;
text lost it"`), when the text is too garbled to label a field, or when the
report is not a grading report at all.

If the document is not a report (a blank page, an invoice, a login page), the
label is `{"lab": null, "_notes": ["not a report: ..."]}`.

## Examples

Text (a GIA dossier, abridged):

```
GIA NATURAL DIAMOND DOSSIER® | PROPORTIONS | GRADING SCALES
April 13, 2022 | 50% | 63% | GIA | GIA | GIA
GIA Report Number 1437038816 | medium | 14.0% 37.0° | COLOR | CLARITY | CUT
Shape and Cutting Style Round Brilliant | very | 62.2%
thick | 42.5% 40.8° | D
Measurements 3.82 - 3.86 x 2.39 mm | (faceted) | COLORLESS | FLAWLESS
5.5% | E
-80% | G | FLAWLESS
GRADING RESULTS | none | NEAR | H
Carat Weight 0.23 carat | Profile to actual proportions | VERY
Color Grade L | FAINT
Clarity Grade VS1 | M | vs1
Cut Grade Good | 0 | VS{2 | GOOD
Polish Very Good | FAIR
Symmetry Good | U | 11
Fluorescence Faint | LIGHT | W | INCLUDED
Clarity Characteristics Twinning Wisp, Indented Natural
Inscription(s): GIA 1437038816 | Z | 13
```

Label:

```json
{"lab": "GIA", "report_type": "GIA Natural Diamond Dossier", "report_number": "1437038816", "report_date": "April 13, 2022", "origin": "natural", "shape_cut": "Round Brilliant", "measurements": "3.82 - 3.86 x 2.39 mm", "carat_weight": "0.23 carat", "color_grade": "L", "clarity_grade": "VS1", "cut_grade": "Good", "polish": "Very Good", "symmetry": "Good", "fluorescence": "Faint", "table_pct": "63%", "depth_pct": "62.2%", "crown_angle": "37.0°", "crown_height": "14.0%", "pavilion_angle": "40.8°", "pavilion_depth": "42.5%", "star_length": "50%", "lower_half": "80%", "girdle": "medium to very thick (faceted)", "girdle_pct": "5.5%", "culet": "none", "clarity_characteristics": ["Twinning Wisp", "Indented Natural"], "inscriptions": ["GIA 1437038816"]}
```

(`-80%` in the text is the diagram's tick mark read as a minus sign; the
lower-half length is `80%`. A leading dash on a diagram number is dropped.)

Text (an IGI laboratory-grown report, abridged):

```
INTERNATIONAL | LABORATORY GROWN DIAMOND REPORT
GEMOLOGICAL | LG841689455
September 30, 2026
ELECTRONIC COPY | IGI Report Number | LG841689455
Description | LABORATORY GROWN DIAMOND
Shape and Cutting Style | SQUARE CUSHION MODIFIED
BRILLIANT
64% | Measurements | 23.78 X 23.11 X 15.85 MM
Thick To | 16%
Very Thick | Carat Weight | 90.09 CARATS
T | Color Grade | VERY LIGHT BROWN
68.6% | Clarity Grade | VS 2
29%
Polish | EXCELLENT
Symmetry | EXCELLENT
Fluorescence | NONE
Inscription(s) | Ä LG841689455
Comments: This Laboratory Grown Diamond was
created by Chemical Vapor Deposition (CVD) growth
process.
Type IIa
--- sideways text ---
Depth | 68.6%
Table | 64%
Girdle | Thick To Very Thick
(Faceted)
Culet | Pointed
```

Label:

```json
{"lab": "IGI", "report_type": "Laboratory Grown Diamond Report", "report_number": "LG841689455", "report_date": "September 30, 2026", "origin": "lab-grown", "identification": "LABORATORY GROWN DIAMOND", "shape_cut": "SQUARE CUSHION MODIFIED BRILLIANT", "measurements": "23.78 X 23.11 X 15.85 MM", "carat_weight": "90.09 CARATS", "color_grade": "VERY LIGHT BROWN", "clarity_grade": "VS 2", "polish": "EXCELLENT", "symmetry": "EXCELLENT", "fluorescence": "NONE", "table_pct": "64%", "depth_pct": "68.6%", "crown_height": "16%", "pavilion_depth": "29%", "girdle": "Thick To Very Thick (Faceted)", "culet": "Pointed", "inscriptions": ["LG841689455"], "comments": ["This Laboratory Grown Diamond was created by Chemical Vapor Deposition (CVD) growth process.", "Type IIa"], "growth_method": "CVD", "additional": {"Type": "IIa"}}
```
