"""v2.1 additions: electrolytes, minerals, vitamins, CRP / hs-CRP and sex hormones."""

from dataclasses import replace

import pytest

from clearlab import units
from clearlab.analytes import CONTEXT_DEPENDENT
from clearlab.explain import context_note
from clearlab.ocr import Char
from clearlab.parse import ParsedRow, parse_words
from clearlab.pipeline import CHECK, Options, evaluate_row, questions_for
from tests.test_explain import FORBIDDEN
from tests.test_parse import words


def one(line: str):
    rows = parse_words(words(line))
    assert len(rows) <= 1, rows
    return rows[0] if rows else None


@pytest.mark.parametrize("line, key, value, unit", [
    ("Sodium 139 mEq/L 136 - 145", "sodium", 139, "mEq/L"),
    ("Na+ 139 mmol/L", "sodium", 139, "mmol/L"),
    ("Potassium (K+) 4.1 mmol/L", "potassium", 4.1, "mmol/L"),
    ("Chloride, serum 101 mmol/L", "chloride", 101, "mmol/L"),
    ("Calcium, Total 9.4 mg/dL 8.6 - 10.2", "calcium", 9.4, "mg/dL"),
    ("Magnesium 0.82 mmol/L", "magnesium", 0.82, "mmol/L"),
    ("Vitamin B12 450 pg/mL 200 - 800", "vitamin_b12", 450, "pg/mL"),
    ("Vit. B12 330 pmol/L", "vitamin_b12", 330, "pmol/L"),
    ("Vitamin D (25-OH) 32.5 ng/mL 30 - 60", "vitamin_d", 32.5, "ng/mL"),
    ("25-OH Vitamin D 61 nmol/L", "vitamin_d", 61, "nmol/L"),
    ("Vitamin D, 25-Hydroxy 41 ng/mL", "vitamin_d", 41, "ng/mL"),
    ("Vitamin D3, 25-hydroxy, total 30 ng/mL", "vitamin_d", 30, "ng/mL"),
    ("Folate, Serum 7.1 ng/mL", "folate", 7.1, "ng/mL"),
    ("hs-CRP 0.8 mg/L 0.0 - 3.0", "hs_crp", 0.8, "mg/L"),
    ("CRP (high sensitivity) 1.2 mg/L", "hs_crp", 1.2, "mg/L"),
    ("C-reactive protein 4.0 mg/L", "crp", 4.0, "mg/L"),
    ("Estradiol (E2) 45 pg/mL", "estradiol", 45, "pg/mL"),
    ("LH 5.2 mIU/mL", "lh", 5.2, "mIU/mL"),
    ("FSH 6.1 IU/L", "fsh", 6.1, "IU/L"),
    ("Progesterone 0.5 ng/mL", "progesterone", 0.5, "ng/mL"),
    ("Prolactin 12 ng/mL", "prolactin", 12, "ng/mL"),
])
def test_new_analytes_are_read(line, key, value, unit):
    r = one(line)
    assert (r.analyte, r.value, r.unit) == (key, value, unit)


@pytest.mark.parametrize("line", [
    "Calcium, ionized 1.21 mmol/L",   # ionized calcium: a different test and range
    "Ionized calcium 1.21 mmol/L",
    "RBC Folate 320 ng/mL",            # red cell folate
    "Folate (RBC) 400 ng/mL",
    "1,25-Dihydroxy Vitamin D 40 pg/mL",
    "25-OH Vitamin D2 3 ng/mL",       # a single fraction, not the total
    "17-OH Progesterone 80 ng/dL",
    "Sodium, urine 80 mmol/L",
    "CA 125 35 U/mL",                 # a tumour marker, not calcium
    "Mg 2.0 mg/dL",                   # "Mg" alone is not accepted (it is also a unit)
])
def test_different_tests_with_similar_names_are_not_read(line):
    assert one(line) is None


def test_b12_digits_are_not_taken_as_the_value():
    # "B12" OCR-looks like "812": it must stay in the name.
    r = one("Vitamin B12 450 pg/mL")
    assert r.printed_name == "Vitamin B12" and r.value == 450


def test_name_extension_never_swallows_the_value():
    r = one("Ferritin, serum 45 ng/mL")
    assert (r.analyte, r.value) == ("ferritin", 45)


def test_v21_conversions():
    assert units.to_canonical("calcium", 2.4, "mmol/L") == pytest.approx(9.619, abs=1e-3)
    assert units.to_canonical("calcium", 4.8, "mEq/L") == pytest.approx(9.619, abs=1e-2)
    assert units.to_canonical("magnesium", 0.85, "mmol/L") == pytest.approx(2.066, abs=1e-3)
    assert units.to_canonical("vitamin_d", 75, "nmol/L") == pytest.approx(30.05, abs=1e-2)
    assert units.to_canonical("vitamin_b12", 300, "pmol/L") == pytest.approx(406.6, abs=0.1)
    assert units.to_canonical("folate", 10, "nmol/L") == pytest.approx(4.414, abs=1e-3)
    assert units.to_canonical("crp", 0.8, "mg/dL") == pytest.approx(8.0)
    assert units.to_canonical("sodium", 140, "mEq/L") == 140


def row(**kw) -> ParsedRow:
    base = dict(analyte="sodium", printed_name="Sodium", name_score=100.0, line_text="",
                value=139.0, value_text="139", value_conf=95.0, unit="mmol/L", unit_text="mmol/L",
                unit_conf=95.0, unit_exact=True)
    base.update(kw)
    return ParsedRow(**base)


@pytest.mark.parametrize("key, value, unit, status", [
    ("sodium", 131, "mmol/L", "low"), ("potassium", 5.6, "mEq/L", "high"),
    ("calcium", 2.4, "mmol/L", "ok"), ("vitamin_d", 18, "ng/mL", "low"),
    ("vitamin_d", 75, "nmol/L", "ok"), ("vitamin_b12", 150, "pg/mL", "low"),
    ("hs_crp", 4.2, "mg/L", "high"), ("hs_crp", 2.0, "mg/L", "ok"),
])
def test_new_analytes_compared_with_cited_range(key, value, unit, status):
    r = evaluate_row(row(analyte=key, value=value, value_text=str(value), unit=unit, unit_text=unit), 45, "female")
    assert r["status"] == status and r["range_source"] == "abim"


@pytest.mark.parametrize("key", sorted(CONTEXT_DEPENDENT))
@pytest.mark.parametrize("sex", ["female", "male", None])
def test_sex_hormones_are_always_check(key, sex):
    unit = units.units_for(key)[0]
    for value in (0.5, 5.0, 50.0, 500.0):
        # Even with a confidently read printed range and an H flag, never compared.
        r = evaluate_row(row(analyte=key, printed_name=key, value=value, value_text=str(value), unit=unit,
                             unit_text=unit, range_low=1.0, range_high=10.0, range_text="1 - 10",
                             range_conf=95, flag="H"), 30, sex)
        assert r["status"] == CHECK and r["context_check"] == "hormone"
        assert r["range"] == "No range applied" and r["range_source"] is None
        assert "cycle" in r["note"] and "pregnancy" in r["note"] and "menopause" in r["note"]


def test_sex_hormones_check_even_without_check_gating():
    r = evaluate_row(row(analyte="lh", value=5.0, value_text="5.0", unit="mIU/mL", unit_text="mIU/mL"),
                     30, "female", Options(check_gating=False))
    assert r["status"] == CHECK


def crp(value=4.0, unit="mg/L", **kw):
    return row(analyte="crp", printed_name="CRP", value=value, value_text=str(value), unit=unit,
               unit_text=unit, **kw)


def test_bare_crp_without_range_is_check():
    r = evaluate_row(crp(), 45, "male")
    assert r["status"] == CHECK and r["context_check"] == "crp_unclear"
    assert "high-sensitivity" in r["note"]


def test_bare_crp_with_standard_range_is_standard_crp():
    r = evaluate_row(crp(12.0, range_high=5.0, range_text="< 5", range_conf=95), 45, "male")
    assert (r["analyte"], r["status"]) == ("crp", "high")
    r = evaluate_row(crp(0.3, unit="mg/dL", range_low=0.0, range_high=0.8, range_text="0.0 - 0.8",
                         range_conf=95), 45, "male")
    assert (r["analyte"], r["status"]) == ("crp", "ok")


def test_bare_crp_with_hs_range_is_hs_crp():
    r = evaluate_row(crp(4.0, range_low=0.0, range_high=3.0, range_text="0.0 - 3.0", range_conf=95), 45, "male")
    assert (r["analyte"], r["status"]) == ("hs_crp", "high")


@pytest.mark.parametrize("limit, conf", [(4.0, 95), (8.0, 20)])
def test_bare_crp_with_unclear_or_unreliable_range_is_check(limit, conf):
    r = evaluate_row(crp(range_high=limit, range_text=f"< {limit}", range_conf=conf), 45, "male")
    assert r["status"] == CHECK and r["context_check"] == "crp_unclear"


@pytest.mark.parametrize("key, reason", [(k, "hormone") for k in sorted(CONTEXT_DEPENDENT)]
                         + [("crp", "crp_unclear")])
@pytest.mark.parametrize("uncertain", [False, True])
def test_context_notes_are_plain_and_non_diagnostic(key, reason, uncertain):
    text = context_note(key, reason, uncertain)
    assert len(text) < 600
    assert not FORBIDDEN.search(text), FORBIDDEN.search(text)


def test_questions_for_context_checks():
    rs = [evaluate_row(row(analyte="fsh", value=6.0, value_text="6.0", unit="mIU/mL", unit_text="mIU/mL"),
                       30, "female"),
          evaluate_row(crp(), 30, "female")]
    qs = questions_for(rs)
    assert any("FSH" in q and "range" in q for q in qs)
    assert any("high-sensitivity" in q for q in qs)
    assert not any("could not read clearly" in q for q in qs)


def _chars(text, confs, alts=None):
    alts = alts or {}
    return tuple(Char(t, c, alts.get(i, ())) for i, (t, c) in enumerate(zip(text, confs)))


def test_confident_digits_keep_a_status():
    r = row(value=139.0, value_text="139", value_conf=96.0, value_chars=_chars("139", [99, 98, 99]))
    assert r.value_chars and evaluate_row(r, 40, "male")["status"] == "ok"


def test_one_weak_digit_is_check_even_with_high_word_confidence():
    # "11.6" read as "21.6": the word is confident, the first digit is not.
    r = row(analyte="wbc", printed_name="WBC", value=21.6, value_text="21.6", value_conf=91.0,
            unit="10^3/µL", unit_text="10^3/µL", value_chars=_chars("21.6", [71, 99, 99, 99]))
    out = evaluate_row(r, 34, "female")
    assert out["status"] == CHECK and "a digit of the value is uncertain" in out["check_reasons"]


def test_strong_alternative_digit_is_check():
    r = row(value=139.0, value_text="139", value_conf=96.0,
            value_chars=_chars("139", [99, 97, 99], {1: (("3", 93.0), ("8", 85.0))}))
    assert evaluate_row(r, 40, "male")["status"] == CHECK


def test_alternative_letter_does_not_cause_check():
    r = row(value=139.0, value_text="139", value_conf=96.0,
            value_chars=_chars("139", [99, 97, 99], {0: (("1", 93.0), ("l", 88.0))}))
    assert evaluate_row(r, 40, "male")["status"] == "ok"


def _printed(value, low, high, **kw):
    return row(value=float(value), value_text=str(value), range_low=low, range_high=high,
               range_text=f"{low} - {high}", range_conf=95.0, **kw)


def test_value_on_printed_limit_without_flags_is_check():
    # HbA1c 3.98 % prints as 20 mmol/mol next to "20 - 38": rounding hides that it is low.
    r = _printed(20, 20.0, 38.0, analyte="hba1c", printed_name="HbA1c", unit="mmol/mol", unit_text="mmol/mol")
    out = evaluate_row(r, 82, "female")
    assert out["status"] == CHECK and "value equals a limit of the printed range" in out["check_reasons"]


def test_value_on_printed_limit_left_unflagged_by_a_flagging_lab_is_normal():
    r = _printed(136, 136.0, 145.0)
    assert evaluate_row(r, 40, "male", flag_column=True)["status"] == "ok"


def test_value_inside_printed_range_is_normal():
    assert evaluate_row(_printed(140, 136.0, 145.0), 40, "male")["status"] == "ok"


@pytest.mark.parametrize("line", ["Vitamin D (25-0H) 37.7 ng/mL 30.0-60.0 ng/mL",
                                  "Vitamin D (25-0H) 49.6 ng/mL (30.0 - 60.0)"])
def test_25_oh_read_with_a_zero_is_not_a_flag(line):
    rows = parse_words(words(line))
    assert len(rows) == 1
    r = rows[0]
    assert (r.analyte, r.value, r.unit, r.flag) == ("vitamin_d", float(line.split()[3]), "ng/mL", "")


def _word_with_chars(ws, text, alts):
    """Give the word ``text`` in ``ws`` per-character confidences and LSTM alternatives."""
    from dataclasses import replace as _replace
    return [_replace(w, chars=_chars(text, [90] * len(text), alts)) if w.text == text else w for w in ws]


def test_blurred_flag_read_as_another_letter_is_recovered():
    ws = _word_with_chars(words("CRP 19.3 i mg/L 0.0-8.0"), "i",
                          {0: (("i", 71.0), ("I", 46.0), ("H", 46.0), ("l", 20.0))})
    r = parse_words(ws)[0]
    assert (r.value, r.unit, r.flag, r.flag_from_alternatives) == (19.3, "mg/L", "H", True)


def test_star_flag_read_as_letters_is_recovered():
    ws = _word_with_chars(words("Potassium 5.2 He 3.5 - 5.0 mmol/L"), "He",
                          {0: (("H", 93.0), ("K", 18.0)), 1: (("e", 82.0), ("s", 77.0), ("*", 74.0))})
    assert parse_words(ws)[0].flag == "H"


def test_ambiguous_alternatives_give_no_flag():
    ws = _word_with_chars(words("CRP 19.3 i mg/L 0.0-8.0"), "i",
                          {0: (("i", 71.0), ("H", 46.0), ("l", 45.0))})
    assert parse_words(ws)[0].flag == ""


def test_recovered_flag_does_not_rule_out_a_lost_decimal_point():
    # "7.9" read as "79" with a High flag recovered from alternatives: still Check.
    r = row(analyte="wbc", printed_name="WBC", value=79.0, value_text="79", unit="10^3/µL",
            unit_text="10^3/µL", flag="H", flag_from_alternatives=True)
    out = evaluate_row(r, 40, "male")
    assert out["status"] == CHECK and "possible misplaced decimal point" in out["check_reasons"]
    # The same flag read directly confirms the value.
    assert evaluate_row(replace(r, flag_from_alternatives=False), 40, "male")["status"] == "high"
