import pytest

from clearlab.ocr import Word
from clearlab.parse import (
    group_lines, is_numeric_like, match_name, parse_number, parse_range, parse_words, resolve_unit, Token,
)


def words(*lines: str, conf: float = 95.0) -> list[Word]:
    """Lay out text lines as OCR words (one word per whitespace-separated token)."""
    out = []
    for i, line in enumerate(lines):
        x = 10
        for tok in line.split():
            out.append(Word(tok, conf, x, 40 * i, 12 * len(tok), 20))
            x += 12 * len(tok) + 15
    return out


def test_group_lines_orders_words():
    ws = words("Glucose 84 mg/dL", "ALT 30 U/L")
    lines = group_lines(list(reversed(ws)))
    assert [[w.text for w in line] for line in lines] == [["Glucose", "84", "mg/dL"], ["ALT", "30", "U/L"]]


@pytest.mark.parametrize("text, comma, value", [
    ("13.2", False, 13.2), ("13,2", True, 13.2), ("6,800", False, 6800.0), ("1.234,5", True, 1234.5),
    ("84", False, 84.0), ("0.34", False, 0.34),
])
def test_parse_number(text, comma, value):
    v, issues = parse_number(text, comma)
    assert v == pytest.approx(value) and issues == []


def test_parse_number_flags_repairs_and_lost_decimals():
    v, issues = parse_number("1O.2", False)
    assert v == pytest.approx(10.2) and "letters read in place of digits" in issues
    v, issues = parse_number("034", True)
    assert "decimal separator may be missing" in issues


def test_numeric_like():
    assert is_numeric_like("84") and is_numeric_like("8&8") and is_numeric_like("(4,0")
    assert not is_numeric_like("T4") and not is_numeric_like("A1C") and not is_numeric_like("HDL")


@pytest.mark.parametrize("text, comma, expected", [
    ("12.0 - 16.0", False, (12.0, 16.0, False)), ("(4,0-5,6)", True, (4.0, 5.6, False)),
    ("< 200", False, (None, 200.0, True)), ("≥ 40", False, (40.0, None, False)),
    ("70 – 99", False, (70.0, 99.0, False)),
])
def test_parse_range(text, comma, expected):
    assert parse_range(text, comma) == expected


def test_parse_range_rejects_inverted():
    assert parse_range("16 - 12", False) is None


def test_match_name_fuzzy_and_short_names_exact():
    assert match_name([Token("Gammaz-glutamyl", 80), Token("transferase", 90)])[0] == "ggt"
    assert match_name([Token("ALT", 95)])[0] == "alt"
    assert match_name([Token("ASX", 95)])[0] is None  # short names never fuzzy-match
    # Dropping a real word is not allowed: this is HbA1c, not hemoglobin.
    assert match_name([Token("Glycated", 95), Token("hemoglobin", 95)])[0] == "hba1c"
    # Trailing leader-dot debris is dropped.
    assert match_name([Token("Platelet", 95), Token("count", 95), Token("seeesse", 10)])[0] == "platelets"


@pytest.mark.parametrize("key, raw, unit, exact", [
    ("creatinine", "pmol/L", "µmol/L", True),  # µ read as p
    ("ft4", "pmol/L", "pmol/L", True),  # valid as printed: never changed
    ("wbc", "x10%9/L", "10^9/L", True),
    ("platelets", "10*3/pL", "10^3/µL", True),
    ("glucose", "mmoVL", "mmol/L", True),
    ("alt", "UL", "U/L", True),
    ("hemoglobin", "s/dL", "g/dL", False),  # only approximate
    ("hba1c", "$0", None, False),
])
def test_resolve_unit(key, raw, unit, exact):
    got, got_exact = resolve_unit(key, raw)
    assert got == unit
    if unit:
        assert got_exact == exact


def test_parse_decimal_comma_report_with_flags():
    rows = parse_words(words(
        "Test Result Flag Unit Reference interval",
        "Creat 33,2 H mg/L 7,0-13,0",
        "Serum urea 0,34 g/L 0,17-0,43",
        "Patient: SYNTHETIC-019 Age: 72 years",
    ))
    by = {r.analyte: r for r in rows}
    assert set(by) == {"creatinine", "urea"}
    c = by["creatinine"]
    assert (c.value, c.unit, c.flag, c.range_low, c.range_high) == (33.2, "mg/L", "H", 7.0, 13.0)
    assert by["urea"].value == pytest.approx(0.34)


def test_parse_sectioned_and_leader_rows():
    rows = parse_words(words(
        "Free thyroxine 15.4 pmol/L 10.3 - 23.2 pmol/L",
        "Hct 44.9% (42.0 - 50.0)",
        "WBC 8.2 x10^9/L (4.0 - 11.0)",
    ))
    by = {r.analyte: r for r in rows}
    assert (by["ft4"].unit, by["ft4"].range_high) == ("pmol/L", 23.2)
    assert (by["hematocrit"].value, by["hematocrit"].unit) == (44.9, "%")
    assert (by["wbc"].unit, by["wbc"].range_low) == ("10^9/L", 4.0)


def test_mixed_decimal_marks_are_not_guessed():
    rows = parse_words(words("Glucose 5.2 mmol/L 3.9-5.5", "ALT 3.1 U/L 1.0-4.0", "HGB 13,2 g/dL 12-16"))
    hgb = next(r for r in rows if r.analyte == "hemoglobin")
    assert hgb.value is None and "value not readable" in hgb.issues


# --------------------------------------------------------------------------- v2: column orders

@pytest.mark.parametrize("line, value, unit, flag, rng", [
    # value | flag word | range | unit (Drlogy-style)
    ("Hemoglobin (Hb) 11.50 Low 13.00 - 17.00 g/dL", 11.5, "g/dL", "L", (13.0, 17.0)),
    ("Total RBC count 6.50 High 4.50 - 5.50 mill/cumm", 6.5, "M/mm3", "H", (4.5, 5.5)),
    ("Cholesterol Total 250.00 High < 200.00 mg/dL", 250.0, "mg/dL", "H", (None, 200.0)),
    # value | flag | range | unit (Flabs-style)
    ("Hct 80 H* 40-50 %", 80.0, "%", "H", (40.0, 50.0)),
    ("Haemoglobin 15 11.5 - 18.0 gm%", 15.0, "g/dL", "", (11.5, 18.0)),
    # value + flag | unit | [range] (ARUP-style), with accession and date columns after it
    ("Hemoglobin A1C 5.7 H % [<=5.6] 18-066-900019 07-Mar-18", 5.7, "%", "H", (None, 5.6)),
    ("WBC 7.2 K/mcL 4.0 to 11.0", 7.2, "K/µL", "", (4.0, 11.0)),
    ("Platelets 250 x10E3/uL 150-450", 250.0, "10^3/µL", "", (150.0, 450.0)),
    # range before the value
    ("Glucose 70 - 99 84 mg/dL", 84.0, "mg/dL", "", (70.0, 99.0)),
])
def test_column_orders(line, value, unit, flag, rng):
    rows = parse_words(words(line))
    assert len(rows) == 1
    r = rows[0]
    assert (r.value, r.unit, r.flag, (r.range_low, r.range_high)) == (value, unit, flag, rng)


def test_normal_flag_word_and_glued_qualifier():
    rows = {r.analyte: r for r in parse_words(words(
        "HDL Cholesterol 50.00 Normal > 40.00 mg/dL",
        "LDL Cholesterol 200.00 VeryHigh < 100.00 mg/dL",
    ))}
    assert rows["hdl"].flag_normal and rows["hdl"].flag == "" and rows["hdl"].unit == "mg/dL"
    assert rows["ldl"].flag == "H"


def test_garbled_flag_word_is_not_a_unit():
    r = parse_words(words("Haemoglobin (Hb) 157 Nomal 140-180 g/l"))[0]
    assert r.unit == "g/L" and r.flag == "" and not r.flag_normal


def test_name_wrapped_onto_its_own_line():
    rows = parse_words(words("HDL Cholesterol", "50.00 > 40.00 mg/dL", "Triglycerides 100.00 < 150.00 mg/dL"))
    assert {r.analyte: r.value for r in rows} == {"hdl": 50.0, "triglycerides": 100.0}


@pytest.mark.parametrize("text, key", [
    ("Cholesterol Total", "total_cholesterol"), ("Bilirubin Total", "bilirubin"),
    ("AST (SGOT)", "ast"), ("TSH, SERUM", "tsh"), ("TSH 3rd Generation", "tsh"),
    ("Packed Cell Volume (PCV)", "hematocrit"), ("HbAlc", "hba1c"), ("Total WBC count", "wbc"),
])
def test_real_world_names(text, key):
    assert match_name([Token(t, 95) for t in text.split()])[0] == key


@pytest.mark.parametrize("text", ["Non-HDL Cholesterol", "Bilirubin Direct", "AST:ALT Ratio",
                                  "VLDL Cholesterol", "Mean corpuscular hemoglobin"])
def test_related_but_different_tests_do_not_match(text):
    assert match_name([Token(t, 95) for t in text.split()])[0] is None


def test_dropping_a_low_confidence_word_never_silently_changes_the_test():
    # "A1Cc" barely read: "Hemoglobin" alone would be a different test, so the name is unclear.
    key, score, _ = match_name([Token("Hemoglobin", 96), Token("A1Cc", 19)])
    assert key == "hba1c" and score < 84


def test_power_of_ten_unit_is_not_split_into_a_number():
    r = parse_words(words("RBC 3.0 10%12/L 4.2-5.9"))[0]
    assert r.value == 3.0 and r.unit_text == "10%12/L"
