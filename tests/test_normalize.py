from certparser.normalize import normalize, parse_clarity, parse_color, parse_date, parse_shape


def test_dates():
    assert parse_date("April 13, 2022") == "2022-04-13"
    assert parse_date("SEPTEMBER 30, 2026") == "2026-09-30"
    assert parse_date("13 Nov 2023") == "2023-11-13"
    assert parse_date("2023-01-05") == "2023-01-05"
    assert parse_date("25/12/2020") == "2020-12-25"
    assert parse_date("03/04/2020") is None  # ambiguous


def test_grades():
    assert parse_clarity("VS 2") == "VS2"
    assert parse_clarity("Internally Flawless") == "IF"
    assert parse_color("L") == {"color_grade": "L"}
    assert parse_color("O-P") == {"color_grade": "O-P"}
    assert parse_color("G (Faint Brown)") == {"color_grade": "G"}
    assert parse_color("Fancy Intense Yellow")["fancy_color"] == {"intensity": "fancy intense", "hue": "yellow"}
    assert parse_color("Light Pink") == {"color_grade": "Light Pink", "fancy_color": {"intensity": "light", "hue": "pink"}}
    assert parse_shape("SQUARE CUSHION MODIFIED BRILLIANT") == "cushion"
    assert parse_shape("Cut-Cornered Rectangular Modified Brilliant") == "radiant"
    assert parse_shape("Square Emerald Cut") == "asscher"


def test_normalize():
    n = normalize({"carat_weight": "0.93 carat", "measurements": "6.26 - 6.30 x 3.82 mm", "polish": "Very Good",
                   "fluorescence": "Strong Blue", "crown_angle": "33.0°", "table_pct": "58%", "origin": "lab-grown"})
    assert n == {"carat_weight": 0.93, "length_mm": 6.30, "width_mm": 6.26, "depth_mm": 3.82, "polish": "VG",
                 "fluorescence_intensity": "strong", "fluorescence_color": "blue", "table_pct": 58.0,
                 "crown_angle_deg": 33.0, "lab_grown": True}


def test_implausible_proportions_are_dropped():
    assert normalize({"depth_pct": "709%", "table_pct": "58%"}) == {"table_pct": 58.0}
