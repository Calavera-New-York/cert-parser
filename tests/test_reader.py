import pymupdf

from certparser.grounding import ungrounded
from certparser.reader import is_garbled, read
from certparser.schema import malformed, ordered, problems


def make_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=400)
    rows = [("Report Number", "1234567890"), ("Carat Weight", "1.01 carat"), ("Color Grade", "F"),
            ("Clarity Grade", "VS1"), ("Polish", "Excellent")]
    page.insert_text((40, 30), "DIAMOND GRADING REPORT " + "about this stone " * 12, fontsize=6)
    for i, (label, value) in enumerate(rows):
        y = 60 + 20 * i
        page.insert_text((40, y), label, fontsize=10)
        page.insert_text((300, y), value, fontsize=10)
    page.insert_text((40, 300), "microprint " * 30, fontsize=1)
    return doc.tobytes()


def test_label_and_value_share_a_row():
    text = read(make_pdf(), ocr="never").to_text()
    assert "Carat Weight | 1.01 carat" in text
    assert "Color Grade | F" in text
    assert "microprint" not in text


def test_garbled_detection():
    assert is_garbled('!"#"$%&"')
    assert not is_garbled("Carat Weight")
    assert not is_garbled("-")


def test_grounding_flags_values_not_in_text():
    text = "Carat Weight | 1.01 carat\nShape | SQUARE CUSHION\nMODIFIED BRILLIANT"
    fields = {"lab": "GIA", "carat_weight": "1.01 carat", "shape_cut": "SQUARE CUSHION MODIFIED BRILLIANT",
              "color_grade": "G", "inscriptions": ["GIA 555"]}
    assert ungrounded(fields, text) == ["color_grade", "inscriptions[0]"]


def test_schema():
    assert problems({"lab": "GIA", "inscriptions": ["x"], "additional": {"Type": "IIa"}}) == []
    assert problems({"origin": "mined"}) and problems({"bogus": "x"}) and problems({"comments": "x"})
    assert list(ordered({"polish": "EX", "lab": "GIA", "culet": ""})) == ["lab", "polish"]


def test_malformed_values():
    assert malformed("measurements", "medium") and malformed("pavilion_angle", "3.5%")
    assert malformed("pavilion_depth", "40.8°") and malformed("pavilion_depth", "3.89 x 3.32 x 2.47 mm")
    assert not malformed("pavilion_depth", "43.0%") and not malformed("measurements", "6.26 - 6.30 x 3.82 mm")
    assert not malformed("crown_angle", "34.0") and not malformed("girdle", "medium")
