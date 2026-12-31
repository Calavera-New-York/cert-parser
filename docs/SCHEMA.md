# Output schema

The parser returns one JSON object per report. It has two layers:

- **Extracted fields**: what the report says, copied as printed. This is what
  the model produces.
- **`normalized`**: the same facts as numbers, ISO dates and canonical grade
  codes. This is computed from the extracted fields by ordinary code
  (`certparser/normalize.py`), so it is deterministic and never invents a value.

A field that is not printed on the report is left out. Nothing is guessed.

## Extracted fields

All values are strings copied from the report unless a type is given. Keys
always appear in this order.

| Key | Meaning |
|---|---|
| `lab` | Issuing laboratory, short name: `GIA`, `IGI`, `HRD`, `GCAL`, `GSI`, `EGL`, `SGL`, `AGS`, `GRS`, `AGL`, `SSEF`, `Gubelin`, ... For a lab not in this list, its name as printed. |
| `report_type` | The report's printed title, e.g. `GIA Natural Diamond Dossier`, `Laboratory Grown Diamond Report`. |
| `report_number` | Report / certificate number. |
| `report_date` | Date of issue as printed. |
| `origin` | `natural` or `lab-grown`: whether the report describes a mined or a laboratory-grown stone. Left out if the report does not make it clear. |
| `identification` | The printed description of what was examined (`Description`, `Identification`, `Species`, `Conclusion`, `Object` lines), e.g. `Laboratory Grown Diamond`, `Natural Corundum`. |
| `variety` | Gem variety when printed separately from the species, e.g. `Ruby`. |
| `shape_cut` | Shape and cutting style. |
| `measurements` | Dimensions as printed, with unit. |
| `carat_weight` | Weight as printed, with unit. |
| `color_grade` | Colour grade (diamonds) or colour description (coloured stones). |
| `color_origin` | Origin of colour, when stated (`Natural`, `Treated`, ...). |
| `color_distribution` | Colour distribution, when stated (`Even`, ...). |
| `clarity_grade` | Clarity grade. |
| `cut_grade` | Overall cut grade. |
| `polish` | Polish grade. |
| `symmetry` | Symmetry grade. |
| `fluorescence` | Fluorescence description. |
| `table_pct` | Table size, percent. |
| `depth_pct` | Total depth, percent. |
| `crown_angle` | Crown angle. |
| `crown_height` | Crown height, percent. |
| `pavilion_angle` | Pavilion angle. |
| `pavilion_depth` | Pavilion depth, percent. |
| `star_length` | Star facet length, percent. |
| `lower_half` | Lower-half (lower girdle) facet length, percent. |
| `girdle` | Girdle description, e.g. `Medium to Slightly Thick (Faceted)`. |
| `girdle_pct` | Girdle thickness, percent. |
| `culet` | Culet description. |
| `clarity_characteristics` | List. The inclusion and blemish types named on the report (the key to symbols, or a `Clarity Characteristics` line). |
| `inscriptions` | List. Each laser inscription. |
| `comments` | List. Each statement in the report's comments section, one entry per sentence or remark. |
| `growth_method` | `CVD` or `HPHT`, when the report states how a laboratory-grown stone was made. |
| `treatment` | The report's statement about treatment or enhancement, as printed (`No evidence of treatment was detected.`, `No Indications of Heating`, ...). |
| `geographic_origin` | Country or region of origin of a natural stone, when the report gives an opinion. |
| `additional` | Object. Every other fact the report states about this particular stone or item, keyed by its printed label: diamond type, optical-performance grades, fingerprint IDs, metal and setting details on jewellery reports, and so on. |

Not extracted: text that is the same on every report of that kind (disclaimers,
grading-scale charts, addresses, web links, security notices).

## `normalized`

| Key | Type | From |
|---|---|---|
| `report_date` | `YYYY-MM-DD` | `report_date` |
| `carat_weight` | number | `carat_weight` |
| `length_mm`, `width_mm`, `depth_mm` | number | `measurements`. For round stones length and width are the largest and smallest diameter. |
| `shape` | canonical shape name (`round`, `oval`, `emerald`, `cushion`, ...) | `shape_cut` |
| `color_grade` | letter grade or range (`D` ... `Z`, `O-P`), else the fancy colour description in title case | `color_grade` |
| `fancy_color` | object with `intensity` and `hue` for fancy-coloured diamonds | `color_grade` |
| `clarity_grade` | `FL`, `IF`, `VVS1`, `VVS2`, `VS1`, `VS2`, `SI1`, `SI2`, `SI3`, `I1`, `I2`, `I3` | `clarity_grade` |
| `cut_grade`, `polish`, `symmetry` | `ID`, `EX`, `VG`, `GD`, `FR`, `PR` | the fields of the same name |
| `fluorescence_intensity` | `none`, `faint`, `medium`, `strong`, `very strong` | `fluorescence` |
| `fluorescence_color` | lower-case colour, when printed | `fluorescence` |
| `table_pct`, `depth_pct`, `crown_height_pct`, `pavilion_depth_pct`, `star_length_pct`, `lower_half_pct`, `girdle_pct` | number | the matching fields |
| `crown_angle_deg`, `pavilion_angle_deg` | number | the matching fields |
| `lab_grown` | boolean | `origin` |

A normalized key is present only when its source field is present and could be
parsed. A proportion outside any physically possible range (a sign that OCR
dropped a decimal point) is left out.
