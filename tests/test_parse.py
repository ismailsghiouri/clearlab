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
