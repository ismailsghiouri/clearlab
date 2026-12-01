import pytest

from clearlab import analytes
from clearlab.analytes import ANALYTES, lookup, normalize_name

EXPECTED_CATEGORIES = {"CBC", "Iron", "Glucose", "Lipids", "Kidney", "Liver", "Thyroid",
                       "Electrolytes", "Minerals", "Vitamins", "Inflammation", "Sex hormones"}


def test_analytes_cover_all_panels():
    assert len(ANALYTES) == 38  # 23 in v2, 15 added in v2.1
    assert {a.category for a in ANALYTES.values()} == EXPECTED_CATEGORIES
    assert analytes.CONTEXT_DEPENDENT == {a.key for a in ANALYTES.values() if a.category == "Sex hormones"}


def test_every_analyte_has_canonical_unit_and_synonyms():
    for key, a in ANALYTES.items():
        assert a.key == key
        assert a.canonical_unit
        assert len(a.synonyms) >= 2


@pytest.mark.parametrize("text, key", [
    ("Hemoglobin", "hemoglobin"),
    ("HAEMOGLOBIN", "hemoglobin"),
    ("Hgb", "hemoglobin"),
    ("Hemoglobin A1c", "hba1c"),
    ("HbA1c", "hba1c"),
    ("A1C", "hba1c"),
    ("WBC", "wbc"),
    ("Leucocytes", "wbc"),
    ("PLT", "platelets"),
    ("Glucose, fasting", "glucose"),
    ("  fasting   glucose ", "glucose"),
    ("LDL-C", "ldl"),
    ("ldl c", "ldl"),
    ("HDL cholesterol", "hdl"),
    ("Cholesterol, total", "total_cholesterol"),
    ("SGPT", "alt"),
    ("SGOT", "ast"),
    ("Gamma-GT", "ggt"),
    ("T. Bilirubin", "bilirubin"),
    ("BUN", "bun"),
    ("Urea", "urea"),
    ("Free T4", "ft4"),
    ("FT4", "ft4"),
    ("Thyroid-stimulating hormone", "tsh"),
])
def test_lookup_synonyms(text, key):
    a = lookup(text)
    assert a is not None and a.key == key


@pytest.mark.parametrize("text", ["", "Amylase", "Vitamin K", "Hemoglobin X"])
def test_lookup_unknown_returns_none(text):
    assert lookup(text) is None


def test_names_are_unambiguous():
    # _build_index raises on ambiguity; every normalized name maps to exactly one key.
    names = analytes.all_names()
    for a in ANALYTES.values():
        for s in a.synonyms:
            assert names[normalize_name(s)] == a.key


def test_normalize_name():
    assert normalize_name("Cholesterol,  LDL-C ") == "cholesterol ldl c"
    assert normalize_name("Ｈｂ") == "hb"  # full-width letters fold via NFKC
