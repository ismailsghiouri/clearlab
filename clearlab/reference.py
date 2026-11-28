"""Reference ranges selected by age and sex, and the in-range comparison.

Ranges live in data/reference_ranges.csv, one row per (analyte, sex, age band),
each with its cited public source. All comparison is done here in code, in the
analyte's canonical unit.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from clearlab import units
from clearlab.analytes import ANALYTES

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "reference_ranges.csv"

LOW, HIGH, OK = "low", "high", "ok"


@dataclass(frozen=True)
class ReferenceRange:
    analyte: str
    sex: str  # "any", "female" or "male"
    age_min: float
    age_max: float  # inclusive; math.inf when open-ended
    low: float | None  # inclusive lower limit, None when there is no lower limit
    high: float | None  # upper limit, None when there is no upper limit
    high_exclusive: bool  # True for limits printed as "< high"
    unit: str
    source: str
    source_url: str
    note: str


def _opt_float(s: str) -> float | None:
    s = s.strip()
    return float(s) if s else None


@lru_cache(maxsize=None)
def load_ranges(path: str | Path = DEFAULT_PATH) -> tuple[ReferenceRange, ...]:
    """Load and validate the reference range table."""
    rows: list[ReferenceRange] = []
    with open(path, newline="", encoding="utf-8") as f:
        for i, r in enumerate(csv.DictReader(f), start=2):
            rr = ReferenceRange(
                analyte=r["analyte"].strip(),
                sex=r["sex"].strip().lower(),
                age_min=float(r["age_min"]) if r["age_min"].strip() else 0.0,
                age_max=float(r["age_max"]) if r["age_max"].strip() else math.inf,
                low=_opt_float(r["low"]),
                high=_opt_float(r["high"]),
                high_exclusive=r["high_exclusive"].strip() == "1",
                unit=r["unit"].strip(),
                source=r["source"].strip(),
                source_url=r["source_url"].strip(),
                note=r["note"].strip(),
            )
            where = f"{path}:{i}"
            if rr.analyte not in ANALYTES:
                raise ValueError(f"{where}: unknown analyte {rr.analyte!r}")
            if rr.unit != ANALYTES[rr.analyte].canonical_unit:
                raise ValueError(f"{where}: unit {rr.unit!r} is not the canonical unit")
            if rr.sex not in ("any", "female", "male"):
                raise ValueError(f"{where}: bad sex {rr.sex!r}")
            if not rr.source or not rr.source_url:
                raise ValueError(f"{where}: every range must cite a source")
            if rr.low is None and rr.high is None:
                raise ValueError(f"{where}: range needs a low or a high limit")
            if rr.low is not None and rr.high is not None and rr.low >= rr.high:
                raise ValueError(f"{where}: low must be below high")
            rows.append(rr)
    return tuple(rows)


def normalize_sex(sex: str | None) -> str | None:
    if sex is None:
        return None
    s = sex.strip().lower()
    if s in ("f", "female", "woman", "w"):
        return "female"
    if s in ("m", "male", "man"):
        return "male"
    return None


def select_range(analyte: str, age: float | None, sex: str | None,
                 path: str | Path = DEFAULT_PATH) -> ReferenceRange | None:
    """Return the best range for this person, or None if no range applies.

    A sex-specific row is preferred over an "any" row. When sex is unknown, only "any"
    rows are used (we never guess). When age is unknown, the adult rows are used.
    Returns None for ages outside every band (e.g. children: ranges are adult-only).
    """
    sex_n = normalize_sex(sex)
    candidates = [
        r for r in load_ranges(path)
        if r.analyte == analyte
        and (age is None or r.age_min <= age <= r.age_max)
        and (r.sex == "any" or r.sex == sex_n)
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda r: r.sex == "any")  # sex-specific first
    return candidates[0]


def classify(value: float, rr: ReferenceRange) -> str:
    """Compare a canonical-unit value with a range: "low", "high" or "ok"."""
    if rr.low is not None and value < rr.low:
        return LOW
    if rr.high is not None:
        if value > rr.high or (rr.high_exclusive and value >= rr.high):
            return HIGH
    return OK


def _fmt(x: float) -> str:
    return f"{x:.3g}" if abs(x) < 1000 else f"{x:.0f}"


def range_in_unit(rr: ReferenceRange, unit: str) -> tuple[float | None, float | None]:
    """The range limits converted to another unit accepted for the analyte."""
    conv = lambda x: None if x is None else units.from_canonical(rr.analyte, x, unit)  # noqa: E731
    return conv(rr.low), conv(rr.high)


def format_range(rr: ReferenceRange, unit: str | None = None) -> str:
    """Human-readable range, e.g. "12 – 16 g/dL", "< 200 mg/dL" or "≥ 50 mg/dL"."""
    unit = unit or rr.unit
    low, high = range_in_unit(rr, unit)
    if low is None:
        return f"{'<' if rr.high_exclusive else '≤'} {_fmt(high)} {unit}"
    if high is None:
        return f"≥ {_fmt(low)} {unit}"
    return f"{_fmt(low)} – {_fmt(high)} {unit}"
