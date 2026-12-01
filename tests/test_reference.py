import math

import pytest

from clearlab import reference
from clearlab.analytes import ANALYTES, CONTEXT_DEPENDENT
from clearlab.reference import classify, format_range, load_ranges, select_range


def test_table_loads_and_every_row_cites_a_source():
    rows = load_ranges()
    assert rows
    for r in rows:
        assert r.source and r.source_url.startswith("https://")
        assert r.unit == ANALYTES[r.analyte].canonical_unit


@pytest.mark.parametrize("key", sorted(set(ANALYTES) - CONTEXT_DEPENDENT))
@pytest.mark.parametrize("sex", ["female", "male"])
def test_every_analyte_has_an_adult_range_for_both_sexes(key, sex):
    rr = select_range(key, 40, sex)
    assert rr is not None
    assert rr.sex in ("any", sex)


@pytest.mark.parametrize("key", sorted(CONTEXT_DEPENDENT))
def test_sex_hormones_have_no_range(key):
    # Their range depends on cycle phase, pregnancy or menopause: never compared (always Check).
    assert select_range(key, 40, "female") is None and select_range(key, 40, "male") is None


def test_v21_ranges_cite_abim():
    for key, lo, hi in [("sodium", 136, 145), ("potassium", 3.5, 5.0), ("chloride", 98, 106),
                        ("calcium", 8.6, 10.2), ("magnesium", 1.6, 2.6), ("vitamin_d", 30, 60),
                        ("vitamin_b12", 200, 800), ("folate", 1.8, 9.0), ("crp", None, 8),
                        ("hs_crp", None, 3.0), ("ft4", 0.8, 1.8)]:
        rr = select_range(key, 40, "female")
        assert (rr.low, rr.high) == (lo, hi), key
        assert "ABIM" in rr.source and rr.source_url.startswith("https://www.abim.org/")


def test_sex_specific_ranges():
    f = select_range("hemoglobin", 34, "F")
    m = select_range("hemoglobin", 34, "Male")
    assert (f.low, f.high) == (12, 16)
    assert (m.low, m.high) == (14, 18)


def test_unknown_sex_never_guesses_sex_specific_range():
    assert select_range("hemoglobin", 34, None) is None
    assert select_range("hemoglobin", 34, "unknown") is None
    assert select_range("glucose", 34, None).sex == "any"


def test_age_selection():
    assert select_range("glucose", 10, "female") is None  # adult-only table
    assert select_range("glucose", 18, "female") is not None
    assert select_range("glucose", 95, "female") is not None
    assert select_range("glucose", None, "female") is not None


@pytest.mark.parametrize("key, sex, value, status", [
    ("glucose", "f", 70, "ok"),
    ("glucose", "f", 69.9, "low"),
    ("glucose", "f", 99, "ok"),
    ("glucose", "f", 99.5, "high"),
    ("total_cholesterol", "m", 199.9, "ok"),
    ("total_cholesterol", "m", 200, "high"),   # "< 200" is exclusive
    ("total_cholesterol", "m", 50, "ok"),      # no lower limit
    ("hdl", "f", 50, "ok"),
    ("hdl", "f", 49.9, "low"),
    ("hdl", "m", 45, "ok"),
    ("hdl", "m", 150, "ok"),                   # no upper limit
    ("hemoglobin", "f", 10.9, "low"),
    ("hemoglobin", "m", 18.0, "ok"),            # inclusive upper limit
    ("hemoglobin", "m", 18.1, "high"),
])
def test_classify(key, sex, value, status):
    assert classify(value, select_range(key, 40, sex)) == status


def test_format_range_and_conversion():
    assert format_range(select_range("hemoglobin", 30, "f")) == "12 – 16 g/dL"
    assert format_range(select_range("total_cholesterol", 30, "f")) == "< 200 mg/dL"
    assert format_range(select_range("hdl", 30, "m")) == "≥ 40 mg/dL"
    low, high = reference.range_in_unit(select_range("glucose", 30, "f"), "mmol/L")
    assert low == pytest.approx(3.885, rel=1e-3) and high == pytest.approx(5.495, rel=1e-3)
    assert format_range(select_range("glucose", 30, "f"), "g/L") == "0.7 – 0.99 g/L"


def test_open_ended_age_is_infinite():
    assert all(r.age_max == math.inf for r in load_ranges())


HEADER = "analyte,sex,age_min,age_max,low,high,high_exclusive,unit,source,source_url,note\n"


@pytest.mark.parametrize("row, msg", [
    ("glucose,any,18,,70,99,0,mg/dL,,,missing source", "cite a source"),
    ("glucose,any,18,,70,99,0,mmol/L,S,https://x,wrong unit", "canonical unit"),
    ("amylase,any,18,,30,110,0,U/L,S,https://x,unknown", "unknown analyte"),
    ("glucose,other,18,,70,99,0,mg/dL,S,https://x,bad sex", "bad sex"),
    ("glucose,any,18,,99,70,0,mg/dL,S,https://x,inverted", "low must be below high"),
    ("glucose,any,18,,,,0,mg/dL,S,https://x,no limits", "low or a high"),
])
def test_validation_rejects_bad_rows(tmp_path, row, msg):
    p = tmp_path / "ranges.csv"
    p.write_text(HEADER + row + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=msg):
        load_ranges(p)
