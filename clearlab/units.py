"""Unit normalization and conversion to each analyte's canonical unit.

Three kinds of units are handled:

* mass concentration (g/L, g/dL, mg/dL, ...), converted with exact SI prefixes;
* molar concentration (mmol/L, µmol/L, ...), converted through the analyte's molar mass;
* analyte-specific units (cell counts, enzyme activity, %, HbA1c IFCC), given as an
  explicit affine map ``canonical = value * factor + offset``.

Conversion is always analyte-aware: the same printed string can mean different things
("G/L" is giga-cells per litre for platelets but "g/L" is grams per litre for
hemoglobin), so a unit is only accepted if it is listed for that analyte.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from clearlab.analytes import ANALYTES


class UnitError(ValueError):
    """Raised when a unit is unknown or not valid for the analyte."""


# Grams per litre represented by one unit.
MASS_G_PER_L: dict[str, float] = {
    "g/L": 1.0,
    "g/dL": 10.0,
    "mg/mL": 1.0,
    "mg/dL": 1e-2,
    "mg/L": 1e-3,
    "µg/dL": 1e-5,
    "µg/L": 1e-6,
    "ng/mL": 1e-6,
    "ng/dL": 1e-8,
    "ng/L": 1e-9,
    "pg/mL": 1e-9,
}

# Moles per litre represented by one unit.
MOLAR_MOL_PER_L: dict[str, float] = {
    "mol/L": 1.0,
    "mmol/L": 1e-3,
    "µmol/L": 1e-6,
    "nmol/L": 1e-9,
    "pmol/L": 1e-12,
}

_ENZYME = {"U/L": (1.0, 0.0), "IU/L": (1.0, 0.0), "µkat/L": (60.0, 0.0)}
_COUNT_E9 = {
    "10^9/L": (1.0, 0.0), "G/L": (1.0, 0.0), "10^3/µL": (1.0, 0.0), "K/µL": (1.0, 0.0),
    "10^3/mm3": (1.0, 0.0), "K/mm3": (1.0, 0.0),
    "/µL": (1e-3, 0.0), "cells/µL": (1e-3, 0.0), "/mm3": (1e-3, 0.0), "cells/mm3": (1e-3, 0.0),
}
# 1 lakh = 100,000: 1 lakh/mm3 = 10^5/µL = 100 x 10^9/L (platelets on South Asian reports).
_PLATELETS = {**_COUNT_E9, "lakh/mm3": (100.0, 0.0)}
_RBC = ("10^12/L", "T/L", "10^6/µL", "M/µL", "million/µL", "10^6/mm3", "M/mm3")
_MONOVALENT = {"mmol/L": (1.0, 0.0), "mEq/L": (1.0, 0.0)}
_GONADOTROPIN = ("mIU/mL", "IU/L", "U/L", "mU/mL")


@dataclass(frozen=True)
class UnitSpec:
    """Units accepted for one analyte.

    ``units`` lists the display spelling of every accepted unit, canonical first.
    Mass/molar units in ``units`` are converted physically; anything else must be in ``extra``.
    """

    units: tuple[str, ...]
    molar_mass: float | None = None  # g/mol, needed to cross between mass and molar units
    extra: dict[str, tuple[float, float]] = field(default_factory=dict)


# Molar masses (g/mol): glucose 180.16, cholesterol 386.65, triglycerides as triolein 885.7,
# creatinine 113.12, urea 60.06, urea nitrogen 2 x 14.007 = 28.014, bilirubin 584.66,
# iron 55.845, thyroxine 776.87, hemoglobin monomer 16114.5.
SPECS: dict[str, UnitSpec] = {
    "hemoglobin": UnitSpec(("g/dL", "g/L", "mmol/L"), molar_mass=16114.5),
    "hematocrit": UnitSpec(("%", "L/L"), extra={"%": (1.0, 0.0), "L/L": (100.0, 0.0)}),
    "rbc": UnitSpec(_RBC, extra={u: (1.0, 0.0) for u in _RBC}),
    "wbc": UnitSpec(tuple(_COUNT_E9), extra=_COUNT_E9),
    "platelets": UnitSpec(tuple(_PLATELETS), extra=_PLATELETS),
    "mcv": UnitSpec(("fL", "µm3"), extra={"fL": (1.0, 0.0), "µm3": (1.0, 0.0)}),
    "ferritin": UnitSpec(("ng/mL", "µg/L")),
    "iron": UnitSpec(("µg/dL", "µmol/L", "mg/L"), molar_mass=55.845),
    "glucose": UnitSpec(("mg/dL", "mmol/L", "g/L"), molar_mass=180.16),
    # HbA1c: NGSP % = 0.09148 * IFCC mmol/mol + 2.152 (IFCC-NGSP master equation).
    "hba1c": UnitSpec(("%", "mmol/mol"), extra={"%": (1.0, 0.0), "mmol/mol": (0.09148, 2.152)}),
    "total_cholesterol": UnitSpec(("mg/dL", "mmol/L", "g/L"), molar_mass=386.65),
    "ldl": UnitSpec(("mg/dL", "mmol/L", "g/L"), molar_mass=386.65),
    "hdl": UnitSpec(("mg/dL", "mmol/L", "g/L"), molar_mass=386.65),
    "triglycerides": UnitSpec(("mg/dL", "mmol/L", "g/L"), molar_mass=885.7),
    "creatinine": UnitSpec(("mg/dL", "µmol/L", "mg/L"), molar_mass=113.12),
    "bun": UnitSpec(("mg/dL", "mmol/L"), molar_mass=28.014),
    "urea": UnitSpec(("mmol/L", "mg/dL", "g/L"), molar_mass=60.06),
    "alt": UnitSpec(tuple(_ENZYME), extra=_ENZYME),
    "ast": UnitSpec(tuple(_ENZYME), extra=_ENZYME),
    "ggt": UnitSpec(tuple(_ENZYME), extra=_ENZYME),
    "bilirubin": UnitSpec(("mg/dL", "µmol/L", "mg/L"), molar_mass=584.66),
    "tsh": UnitSpec(
        ("mIU/L", "µIU/mL", "mU/L", "µU/mL"),
        extra={u: (1.0, 0.0) for u in ("mIU/L", "µIU/mL", "mU/L", "µU/mL")},
    ),
    "ft4": UnitSpec(("ng/dL", "pmol/L"), molar_mass=776.87),
    # --- v2.1 ---
    # Monovalent ions: 1 mEq/L = 1 mmol/L.
    "sodium": UnitSpec(("mmol/L", "mEq/L"), extra=_MONOVALENT),
    "potassium": UnitSpec(("mmol/L", "mEq/L"), extra=_MONOVALENT),
    "chloride": UnitSpec(("mmol/L", "mEq/L"), extra=_MONOVALENT),
    # Divalent ions: 1 mEq/L = 0.5 mmol/L. Calcium 40.078 g/mol: 1 mEq/L = 20.039 mg/L = 2.0039 mg/dL.
    # Magnesium 24.305 g/mol: 1 mEq/L = 12.1525 mg/L = 1.21525 mg/dL.
    "calcium": UnitSpec(("mg/dL", "mmol/L", "mg/L", "mEq/L"), molar_mass=40.078,
                        extra={"mEq/L": (2.0039, 0.0)}),
    "magnesium": UnitSpec(("mg/dL", "mmol/L", "mg/L", "mEq/L"), molar_mass=24.305,
                          extra={"mEq/L": (1.21525, 0.0)}),
    # 25-hydroxyvitamin D3 400.64 g/mol (1 ng/mL = 2.496 nmol/L).
    "vitamin_d": UnitSpec(("ng/mL", "nmol/L", "µg/L"), molar_mass=400.64),
    # Cyanocobalamin 1355.37 g/mol (1 pmol/L = 1.355 pg/mL).
    "vitamin_b12": UnitSpec(("pg/mL", "pmol/L", "ng/L"), molar_mass=1355.37),
    # Folic acid 441.4 g/mol (1 nmol/L = 0.4414 ng/mL).
    "folate": UnitSpec(("ng/mL", "nmol/L", "µg/L"), molar_mass=441.4),
    "crp": UnitSpec(("mg/L", "mg/dL")),
    "hs_crp": UnitSpec(("mg/L", "mg/dL")),
    # Sex hormones (always marked Check; units are still converted for display and scoring).
    "estradiol": UnitSpec(("pg/mL", "pmol/L", "ng/L"), molar_mass=272.38),
    "lh": UnitSpec(_GONADOTROPIN, extra={u: (1.0, 0.0) for u in _GONADOTROPIN}),
    "fsh": UnitSpec(_GONADOTROPIN, extra={u: (1.0, 0.0) for u in _GONADOTROPIN}),
    "progesterone": UnitSpec(("ng/mL", "nmol/L", "µg/L"), molar_mass=314.46),
    # Prolactin in mIU/L: 1 ng/mL = 21.2 mIU/L (WHO 3rd IS 84/500; the factor varies by assay).
    "prolactin": UnitSpec(("ng/mL", "µg/L", "mIU/L"),
                          extra={"ng/mL": (1.0, 0.0), "µg/L": (1.0, 0.0), "mIU/L": (1 / 21.2, 0.0)}),
}

_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def normalize_unit(unit: str) -> str:
    """Return a lowercase, spacing-free comparison key for a printed unit.

    Folds µ/μ/u/mc, the many spellings of powers of ten (x10^9, 10*9, 10E9, ×10⁹),
    "mm³"/"cu mm"/"cumm" (a bare "cumm" on a count means per mm³), "million"/"thou"/"lakh"
    prefixes on counts, "gm" for g, and the old "g%"/"mg%" (per 100 mL, i.e. per dL).
    """
    s = unicodedata.normalize("NFKC", unit).strip()
    s = s.replace("µ", "u").replace("μ", "u").translate(_SUPERSCRIPTS)
    s = re.sub(r"\s+", "", s).lower()
    s = re.sub(r"^[x×*]?10(?:\^|\*|e|\*\*)?(\d+)", r"10^\1", s)
    s = re.sub(r"(^|/)mc(?=[lg])", r"\1u", s)  # "K/mcL", "mcg/dL"
    s = s.replace("cumm", "mm3").replace("mm^3", "mm3").replace("/cmm", "/mm3")
    if s in ("mm3", "cmm"):
        s = "/mm3"
    s = re.sub(r"^(?:mill|million|millions|mil)/", "m/", s)
    s = re.sub(r"^(?:thou|thousand)/", "k/", s)
    s = re.sub(r"^lakhs?/", "lakh/", s)
    s = re.sub(r"(^|/)gms?(?=/|%|$)", r"\1g", s)  # "gm/dL", "gm%"
    s = re.sub(r"^([mu]?g)%$", r"\1/dl", s)  # "g%" = g per 100 mL = g/dL
    return s


def _index(key: str) -> dict[str, str]:
    """Normalized unit -> display unit for one analyte."""
    return {normalize_unit(u): u for u in SPECS[key].units}


_INDEXES = {key: _index(key) for key in SPECS}


def canonical_unit(key: str) -> str:
    return ANALYTES[key].canonical_unit


def units_for(key: str) -> tuple[str, ...]:
    """Display spellings of every unit accepted for the analyte (canonical first)."""
    return SPECS[key].units


def resolve_unit(key: str, unit: str) -> str:
    """Map a printed unit to its display spelling for this analyte, or raise UnitError."""
    if key not in SPECS:
        raise UnitError(f"Unknown analyte {key!r}")
    display = _INDEXES[key].get(normalize_unit(unit))
    if display is None:
        raise UnitError(f"Unit {unit!r} is not supported for {key}")
    return display


def is_supported(key: str, unit: str) -> bool:
    try:
        resolve_unit(key, unit)
    except UnitError:
        return False
    return True


def _affine_to_canonical(key: str, unit: str) -> tuple[float, float]:
    """Return (factor, offset) with canonical = value * factor + offset."""
    unit = resolve_unit(key, unit)
    spec = SPECS[key]
    canon = canonical_unit(key)
    if unit in spec.extra:
        return spec.extra[unit]
    # Physical conversion: express both units in g/L or mol/L.
    def to_si(u: str) -> tuple[str, float]:
        if u in MASS_G_PER_L:
            return "mass", MASS_G_PER_L[u]
        if u in MOLAR_MOL_PER_L:
            return "molar", MOLAR_MOL_PER_L[u]
        raise UnitError(f"No conversion rule for {u!r} ({key})")

    kind_u, f_u = to_si(unit)
    kind_c, f_c = to_si(canon)
    if kind_u == kind_c:
        return f_u / f_c, 0.0
    if spec.molar_mass is None:
        raise UnitError(f"{key} needs a molar mass to convert {unit} to {canon}")
    if kind_u == "molar":  # mol/L -> g/L
        return f_u * spec.molar_mass / f_c, 0.0
    return f_u / spec.molar_mass / f_c, 0.0  # g/L -> mol/L


def to_canonical(key: str, value: float, unit: str) -> float:
    """Convert ``value`` expressed in ``unit`` to the analyte's canonical unit."""
    factor, offset = _affine_to_canonical(key, unit)
    return value * factor + offset


def from_canonical(key: str, value: float, unit: str) -> float:
    """Convert a canonical-unit ``value`` to ``unit``."""
    factor, offset = _affine_to_canonical(key, unit)
    return (value - offset) / factor


def convert(key: str, value: float, from_unit: str, to_unit: str) -> float:
    return from_canonical(key, to_canonical(key, value, from_unit), to_unit)
