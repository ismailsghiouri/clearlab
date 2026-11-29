import pytest

from clearlab import units
from clearlab.analytes import ANALYTES
from clearlab.units import UnitError, convert, normalize_unit, resolve_unit, to_canonical


@pytest.mark.parametrize("key, value, unit, expected", [
    # glucose: 1 mmol/L = 18.016 mg/dL, 1 g/L = 100 mg/dL
    ("glucose", 5.5, "mmol/L", 99.09),
    ("glucose", 1.0, "g/L", 100.0),
    ("glucose", 100, "mg/dl", 100.0),
    # cholesterol 1 mmol/L = 38.67 mg/dL; triglycerides 1 mmol/L = 88.57 mg/dL
    ("total_cholesterol", 5.17, "mmol/L", 199.9),
    ("ldl", 1.6, "g/L", 160.0),
    ("hdl", 1.0, "mmol/L", 38.67),
    ("triglycerides", 1.7, "mmol/L", 150.6),
    # hemoglobin g/L <-> g/dL, and mmol/L (monomer)
    ("hemoglobin", 130, "g/L", 13.0),
    ("hemoglobin", 8.0, "mmol/L", 12.89),
    # creatinine 88.4 umol/L = 1 mg/dL, 10 mg/L = 1 mg/dL
    ("creatinine", 88.4, "µmol/L", 1.0),
    ("creatinine", 88.4, "umol/L", 1.0),
    ("creatinine", 10, "mg/L", 1.0),
    # bilirubin 17.1 umol/L = 1 mg/dL
    ("bilirubin", 17.1, "µmol/L", 1.0),
    ("iron", 17.9, "µmol/L", 99.96),
    ("ft4", 15, "pmol/L", 1.165),
    # HbA1c IFCC -> NGSP
    ("hba1c", 48, "mmol/mol", 6.543),
    ("hba1c", 42, "mmol/mol", 5.994),
    # urea mg/dL -> mmol/L; BUN mmol/L -> mg/dL
    ("urea", 30, "mg/dL", 4.995),
    ("urea", 0.30, "g/L", 4.995),
    ("bun", 5.0, "mmol/L", 14.01),
    # hematocrit
    ("hematocrit", 0.42, "L/L", 42.0),
    # counts
    ("wbc", 7400, "/µL", 7.4),
    ("wbc", 7.4, "K/uL", 7.4),
    ("platelets", 250, "G/L", 250.0),
    ("platelets", 250000, "/mm3", 250.0),
    ("rbc", 4.5, "million/µL", 4.5),
    # enzymes
    ("alt", 0.5, "µkat/L", 30.0),
    ("ast", 25, "IU/L", 25.0),
    ("tsh", 2.0, "µIU/mL", 2.0),
])
def test_to_canonical_known_values(key, value, unit, expected):
    assert to_canonical(key, value, unit) == pytest.approx(expected, rel=2e-3)


@pytest.mark.parametrize("printed", [
    "10^9/L", "10*9/L", "x10^9/L", "X10E9/l", "×10⁹/L", "10 ^ 9 / L", "10e9/L", "G/L", "g/l",
])
def test_power_of_ten_spellings(printed):
    assert resolve_unit("wbc", printed) in ("10^9/L", "G/L")
    assert to_canonical("wbc", 6.5, printed) == pytest.approx(6.5)


@pytest.mark.parametrize("printed", ["µmol/L", "μmol/L", "umol/l", "UMOL/L"])
def test_micro_spellings(printed):
    assert resolve_unit("creatinine", printed) == "µmol/L"


def test_g_per_l_is_grams_for_hemoglobin_but_giga_for_platelets():
    assert to_canonical("hemoglobin", 120, "g/L") == pytest.approx(12.0)
    assert to_canonical("platelets", 120, "G/L") == pytest.approx(120.0)


@pytest.mark.parametrize("key, unit", [
    ("hemoglobin", "mg/dL"),
    ("glucose", "U/L"),
    ("wbc", "mmol/L"),
    ("alt", "mg/dL"),
    ("tsh", "banana"),
])
def test_unsupported_units_raise(key, unit):
    assert not units.is_supported(key, unit)
    with pytest.raises(UnitError):
        to_canonical(key, 1.0, unit)


def test_unknown_analyte_raises():
    with pytest.raises(UnitError):
        to_canonical("sodium", 140, "mmol/L")


def test_every_analyte_has_specs_with_canonical_first():
    assert set(units.SPECS) == set(ANALYTES)
    for key, a in ANALYTES.items():
        assert units.units_for(key)[0] == a.canonical_unit
        assert to_canonical(key, 3.0, a.canonical_unit) == pytest.approx(3.0)


@pytest.mark.parametrize("key", sorted(ANALYTES))
def test_round_trip_every_unit(key):
    for unit in units.units_for(key):
        for v in (0.7, 5.0, 123.0):
            back = units.from_canonical(key, to_canonical(key, v, unit), unit)
            assert back == pytest.approx(v, rel=1e-9)


def test_convert_between_non_canonical_units():
    # 5.5 mmol/L glucose -> g/L
    assert convert("glucose", 5.5, "mmol/L", "g/L") == pytest.approx(0.9909, rel=1e-3)


def test_normalize_unit():
    assert normalize_unit(" mg / dL ") == "mg/dl"
    assert normalize_unit("x10^3/µL") == "10^3/ul"
    assert normalize_unit("thou/uL") == "k/ul"
    assert normalize_unit("cells/cumm") == "cells/mm3"


@pytest.mark.parametrize("key, value, printed, expected", [
    ("hemoglobin", 15, "gm%", 15.0), ("hemoglobin", 15, "gm/dL", 15.0),
    ("rbc", 5.2, "mill/cumm", 5.2), ("rbc", 5.5, "Million/cumm", 5.5), ("rbc", 4.6, "M/mcL", 4.6),
    ("wbc", 9000, "cumm", 9.0), ("wbc", 5000, "/cumm", 5.0), ("wbc", 7.2, "K/mcL", 7.2),
    ("wbc", 7.2, "x10E3/uL", 7.2), ("platelets", 2.5, "Lakhs/cumm", 250.0),
    ("iron", 110, "mcg/dL", 110.0), ("glucose", 90, "mg%", 90.0),
])
def test_v2_unit_spellings(key, value, printed, expected):
    assert to_canonical(key, value, printed) == pytest.approx(expected)
