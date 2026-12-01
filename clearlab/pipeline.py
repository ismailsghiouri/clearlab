"""End-to-end reading: image -> OCR -> parsed rows -> unit conversion -> range comparison.

analyze(image, age, sex) returns one dict per test, in the shape render_results() expects
(name, value, unit, lo, hi, v, range, status, read, note) plus provenance fields
(range_source, range_source_label, source_url, check_reasons, ...).

Range priority: the lab's own printed range when it was parsed confidently, otherwise the
cited reference range for the person's age and sex (data/reference_ranges.csv, ABIM).
All comparisons are done here in code.

A row is marked "check" (never guessed) when:
  * OCR confidence is low for the name, value or unit;
  * (v2.1) one digit of the value is weak: its own confidence is low, or Tesseract's LSTM
    found another digit (or a decimal separator) almost as likely, even when the word as a
    whole was read with high confidence (e.g. "11.6" read as "21.6");
  * the value is unreadable, had to be repaired, or is physiologically implausible;
  * the unit is missing or unknown for that test;
  * no reference range applies (ranges are adult-only);
  * the value is far outside the range (>5x the upper limit or <1/5 of the lower) but would
    fall within or near it with the decimal point moved one place;
  * the lab's printed H/L flag (or its absence, on a report that prints flags) disagrees with
    the computed status;
  * (v2.1) the value equals a limit of the lab's printed range and the report prints no flags
    that settle it: both numbers are rounded, so the true value may lie on either side;
  * (v2.1) the test is a sex hormone (estradiol, LH, FSH, progesterone, prolactin), whose range
    depends on the menstrual cycle phase, pregnancy or menopause: always Check, never compared;
  * (v2.1) a CRP whose printed name does not say high-sensitivity and whose printed range does
    not tell standard CRP from hs-CRP.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from clearlab import units
from clearlab.analytes import ANALYTES, CONTEXT_DEPENDENT
from clearlab.explain import context_note, explain
from clearlab.ocr import DEFAULT_PREPROCESS, Preprocess, read_words
from clearlab.parse import ParsedRow, parse_words
from clearlab.questions import questions_for  # re-exported; UI text, not analysis
from clearlab.reference import (
    HIGH, LOW, OK, ReferenceRange, _fmt, classify, normalize_sex, range_in_unit, select_range,
)

CHECK = "check"

# Confidence thresholds (Tesseract word confidence 0-100), tuned on the dev split only.
VALUE_CONF_MIN = 50.0
UNIT_CONF_MIN = 30.0
RANGE_CONF_MIN = 60.0
NAME_SCORE_MIN = 84.0
# Per-character confidence of the value's digits (v2.1), tuned on the dev splits only: a digit
# below CHAR_CONF_MIN, or a different digit / decimal separator offered by the LSTM at
# CHAR_ALT_MAX or above, makes the value uncertain.
CHAR_CONF_MIN = 92.0
CHAR_ALT_MAX = 80.0
_NUMERIC_CHARS = frozenset("0123456789.,")

# Wide sanity limits in canonical units. These are NOT reference ranges: they bound what a
# printed human result can plausibly be, to catch OCR errors such as a lost decimal point.
PLAUSIBLE_LIMITS: dict[str, tuple[float, float]] = {
    "hemoglobin": (2.0, 25.0), "hematocrit": (8.0, 75.0), "rbc": (0.5, 10.0),
    "wbc": (0.1, 300.0), "platelets": (1.0, 3000.0), "mcv": (40.0, 160.0),
    "ferritin": (0.5, 50000.0), "iron": (2.0, 1000.0),
    "glucose": (10.0, 2000.0), "hba1c": (2.5, 20.0),
    "total_cholesterol": (30.0, 1500.0), "ldl": (5.0, 1000.0), "hdl": (3.0, 250.0),
    "triglycerides": (10.0, 10000.0),
    "creatinine": (0.05, 25.0), "bun": (1.0, 300.0), "urea": (0.3, 100.0),
    "alt": (1.0, 20000.0), "ast": (1.0, 20000.0), "ggt": (1.0, 5000.0), "bilirubin": (0.05, 50.0),
    "tsh": (0.001, 500.0), "ft4": (0.05, 10.0),
    # v2.1
    "sodium": (100.0, 185.0), "potassium": (1.0, 10.0), "chloride": (60.0, 140.0),
    "calcium": (3.0, 18.0), "magnesium": (0.3, 8.0),
    "vitamin_d": (1.0, 250.0), "vitamin_b12": (20.0, 10000.0), "folate": (0.3, 100.0),
    "crp": (0.01, 600.0), "hs_crp": (0.01, 600.0),
    "estradiol": (1.0, 60000.0), "lh": (0.02, 300.0), "fsh": (0.02, 300.0),
    "progesterone": (0.01, 500.0), "prolactin": (0.2, 10000.0),
}
# A bare "CRP": a printed upper limit at or below this (mg/L) means high-sensitivity CRP ...
CRP_HS_MAX_LIMIT = 3.0
# ... and at or above this, standard CRP (labs print about 5 to 10 mg/L). In between: unclear.
CRP_STANDARD_MIN_LIMIT = 5.0
# Decimal-shift guard: a value this many times beyond a range limit, which would fall within
# (or near) the range if its decimal point moved one place, is marked "check": a lost or
# misread decimal point ("7.9" read as "79") is a common OCR error.
DECIMAL_SHIFT_FACTOR = 5.0
DECIMAL_SHIFT_NEAR = 1.5  # "near the range": within this factor of a limit
# A printed range is trusted only if each limit is within this factor of the cited range's
# limit (catches a misread decimal point or unit in the printed range).
PRINTED_RANGE_MAX_RATIO = 3.0

LAB_SOURCE = "lab"
CITED_SOURCE = "abim"
READ_OK = "Read with confidence"
READ_UNCERTAIN = "Uncertain reading: check your report"
ADULT_ONLY_NOTE = (
    "ClearLab's reference ranges are for adults (18 and over), so this value was not compared. "
    "Your doctor can tell you which range applies to you."
)
FLAG_MISMATCH_NOTE = (
    "Your lab marked this value differently from what ClearLab computed. "
    "Please compare it with your printed report before relying on it."
)


@dataclass(frozen=True)
class Options:
    """Pipeline switches, used for the evaluation's ablations."""

    preprocess: Preprocess = DEFAULT_PREPROCESS
    use_printed_range: bool = True
    check_gating: bool = True  # False = never output "check" for reading problems


DEFAULT_OPTIONS = Options()


HORMONE_REASON = "range depends on cycle phase, pregnancy or menopause"
CRP_UNCLEAR_REASON = "not clear whether standard CRP or hs-CRP"


def crp_kind(row: ParsedRow) -> str | None:
    """For a row named plain "CRP": "hs_crp" or "crp" from the lab's printed range, or None.

    The printed name already decided rows that say high-sensitivity (clearlab/parse.py). Only a
    confidently read printed upper limit can tell the two tests apart; otherwise it is unclear.
    """
    if row.unit is None or row.range_high is None or row.range_conf < RANGE_CONF_MIN:
        return None
    limit = units.to_canonical("crp", row.range_high, row.unit)
    if limit <= CRP_HS_MAX_LIMIT:
        return "hs_crp"
    if limit >= CRP_STANDARD_MIN_LIMIT:
        return "crp"
    return None


def _printed_range(row: ParsedRow, unit: str, cited: ReferenceRange | None) -> ReferenceRange | None:
    """The lab's printed range as a ReferenceRange (canonical unit), if it is trustworthy."""
    if row.range_low is None and row.range_high is None:
        return None
    if row.range_conf < RANGE_CONF_MIN:
        return None
    conv = lambda x: None if x is None else units.to_canonical(row.analyte, x, unit)  # noqa: E731
    low, high = conv(row.range_low), conv(row.range_high)
    if cited is not None:
        for printed, ref in ((low, cited.low), (high, cited.high)):
            if printed is not None and ref:
                ratio = printed / ref
                if not 1 / PRINTED_RANGE_MAX_RATIO <= ratio <= PRINTED_RANGE_MAX_RATIO:
                    return None
    return ReferenceRange(
        analyte=row.analyte, sex="any", age_min=0, age_max=float("inf"), low=low, high=high,
        high_exclusive=row.range_high_exclusive, unit=units.canonical_unit(row.analyte),
        source="Reference range printed on your lab report", source_url="", note=row.range_text,
    )


def decimal_shift_suspect(value: float, rr: ReferenceRange) -> bool:
    """Whether value (canonical unit) looks like an in-range value with a misplaced decimal point."""
    far_high = rr.high is not None and value > DECIMAL_SHIFT_FACTOR * rr.high
    far_low = rr.low is not None and value < rr.low / DECIMAL_SHIFT_FACTOR
    if not (far_high or far_low):
        return False
    shifted = value / 10 if far_high else value * 10
    return ((rr.low is None or shifted >= rr.low / DECIMAL_SHIFT_NEAR)
            and (rr.high is None or shifted <= rr.high * DECIMAL_SHIFT_NEAR))


def _printed_decimals(text: str) -> int:
    """Digits after the decimal separator in a printed number ("26.3" -> 1, "206" -> 0)."""
    m = re.search(r"[.,](\d+)\s*$", text.strip())
    return len(m.group(1)) if m else 0


def decimal_shift_ruled_out(row: ParsedRow, value: float, rr: ReferenceRange, source: str | None) -> bool:
    """Whether the lab's own printing confirms a far-out value, so no decimal point was lost.

    * the lab printed an H (or L) flag on the same side as the value (read directly, not
      recovered from OCR alternatives); or
    * the lab's printed range was read confidently (and is the range used), and the value's
      printed decimals fit it: far above the range, at least as many decimals as the range
      ("206" next to "10 - 40" is consistent, while "79" next to "4.0 - 11.0" suggests "7.9"
      lost its decimal point); far below, no more decimals than the range.
    """
    far_high = rr.high is not None and value > rr.high
    if row.flag == ("H" if far_high else "L") and not row.flag_from_alternatives:
        return True
    if source == LAB_SOURCE and row.range_text:
        range_dp = max(_printed_decimals(x) for x in re.findall(r"\d+(?:[.,]\d+)?", row.range_text))
        value_dp = _printed_decimals(row.value_text)
        return value_dp >= range_dp if far_high else value_dp <= range_dp
    return False


def at_printed_limit(row: ParsedRow) -> bool:
    """Whether the printed value is exactly an inclusive limit of the printed range."""
    if row.value is None:
        return False
    return row.value == row.range_low or (row.value == row.range_high and not row.range_high_exclusive)


def _range_text(rr: ReferenceRange, unit: str) -> str:
    low, high = range_in_unit(rr, unit)
    if low is None:
        return f"{'<' if rr.high_exclusive else '≤'} {_fmt(high)} {unit}"
    if high is None:
        return f"≥ {_fmt(low)} {unit}"
    return f"{_fmt(low)} – {_fmt(high)} {unit}"


def _bar_limits(rr: ReferenceRange, unit: str) -> tuple[float, float]:
    """(lo, hi) for the range bar, in the display unit; open ends get a sensible stand-in."""
    low, high = range_in_unit(rr, unit)
    if low is None:
        low = 0.0
    if high is None:
        high = low * 1.6
    return low, high


UNIT_DOUBTS = ("unit read approximately", "unit read with low confidence")


def weak_digit(row: ParsedRow) -> bool:
    """Whether a digit of the value is uncertain at character level (False when not known)."""
    for c in row.value_chars:
        if c.text not in _NUMERIC_CHARS:
            continue
        if c.text.isdigit() and c.conf < CHAR_CONF_MIN:
            return True
        if any(a != c.text and a in _NUMERIC_CHARS and conf >= CHAR_ALT_MAX for a, conf in c.alternatives):
            return True
    return False


def reading_issues(row: ParsedRow) -> list[str]:
    """Reasons the OCR reading of this row is uncertain (empty if it is solid)."""
    issues = list(row.issues)
    if row.name_score < NAME_SCORE_MIN:
        issues.append("test name unclear")
    if row.value is not None and row.value_conf < VALUE_CONF_MIN:
        issues.append("value read with low confidence")
    elif row.value is not None and weak_digit(row):
        issues.append("a digit of the value is uncertain")
    if not row.unit_text:
        issues.append("unit missing")
    elif row.unit is None:
        issues.append("unit not recognized")
    elif not row.unit_exact:
        issues.append("unit read approximately")
    elif row.unit_conf < UNIT_CONF_MIN:
        issues.append("unit read with low confidence")
    if row.value is not None and row.unit is not None:
        canon = units.to_canonical(row.analyte, row.value, row.unit)
        lo, hi = PLAUSIBLE_LIMITS[row.analyte]
        if not lo <= canon <= hi:
            issues.append("value implausible for this test")
    return issues


def evaluate_row(row: ParsedRow, age: float | None, sex: str | None,
                 options: Options = DEFAULT_OPTIONS, flag_column: bool = False) -> dict:
    """Compare one parsed row with its reference range and build the result dict.

    ``flag_column`` says the report prints flags (some row has H, L or an explicit "Normal"),
    so a row without a flag is one the lab considers within its range.
    """
    context = None  # "hormone" or "crp_unclear": marked Check whatever the value
    if row.analyte == "crp":
        kind = crp_kind(row)
        if kind == "hs_crp":
            row = replace(row, analyte="hs_crp")
        elif kind is None:
            context = "crp_unclear"
    elif row.analyte in CONTEXT_DEPENDENT:
        context = "hormone"
    if context is not None:
        return _context_result(row, context)

    a = ANALYTES[row.analyte]
    issues = reading_issues(row)
    unit = row.unit
    cited = select_range(row.analyte, age, sex)
    if age is not None and age < 18:
        cited = None
    # A unit read approximately or with low confidence is accepted only when the lab's printed
    # range, read in that same unit, agrees with the cited range: a wrong unit (mg/L for mg/dL)
    # would put the printed range off by a factor of 10 or more.
    if unit is not None and _printed_range(row, unit, select_range(row.analyte, age, sex)) is not None:
        issues = [i for i in issues if i not in UNIT_DOUBTS]

    rr, source = None, None
    if unit is not None and cited is not None:
        printed = _printed_range(row, unit, cited) if options.use_printed_range else None
        rr, source = (printed, LAB_SOURCE) if printed else (cited, CITED_SOURCE)

    canonical = (units.to_canonical(row.analyte, row.value, unit)
                 if row.value is not None and unit is not None else None)
    computed = classify(canonical, rr) if canonical is not None and rr is not None else None

    if (computed is not None and decimal_shift_suspect(canonical, rr)
            and not decimal_shift_ruled_out(row, canonical, rr, source)):
        issues.append("possible misplaced decimal point")
    reasons = list(issues)
    if cited is None:
        reasons.append("no reference range for this age")
    if (computed == OK and source == LAB_SOURCE and not (row.flag or row.flag_normal or flag_column)
            and at_printed_limit(row)):
        reasons.append("value equals a limit of the printed range")
    if computed is not None and (row.flag or row.flag_normal or flag_column):
        expected = {"H": HIGH, "L": LOW}.get(row.flag, OK)
        if computed != expected:
            reasons.append("lab flag disagrees")

    if not options.check_gating:
        status = computed or CHECK
    else:
        status = CHECK if reasons or computed is None else computed

    if status == CHECK and cited is None and not issues:
        note = ADULT_ONLY_NOTE
    elif status == CHECK and reasons == ["lab flag disagrees"]:
        note = FLAG_MISMATCH_NOTE
    else:
        note = explain(row.analyte, status)

    if rr is not None and unit is not None:
        range_text = (re.sub(r"\s*[-–—~]\s*", " – ", row.range_text) if source == LAB_SOURCE
                      else _range_text(rr, unit))
        if source == LAB_SOURCE and unit not in range_text:
            range_text = f"{range_text} {unit}"
        lo, hi = _bar_limits(rr, unit)
    else:
        range_text, lo, hi = "No range applied", None, None

    return {
        "name": a.name,
        "value": row.value_text or "?",
        "unit": unit or row.unit_text,
        "lo": lo,
        "hi": hi,
        "v": row.value,
        "range": range_text,
        "status": status,
        "read": READ_UNCERTAIN if issues else READ_OK,
        "note": note,
        # provenance
        "analyte": row.analyte,
        "printed_name": row.printed_name,
        "printed_unit": row.unit_text,
        "value_conf": row.value_conf,
        "flag": row.flag,
        "canonical_value": canonical,
        "canonical_unit": a.canonical_unit,
        "computed_status": computed,
        "range_source": source,
        "range_source_label": {LAB_SOURCE: "Your lab's printed range",
                               CITED_SOURCE: "ABIM reference range (2026)"}.get(source, "No range applied"),
        "source_url": rr.source_url if rr is not None else "",
        "check_reasons": reasons,
    }


def _context_result(row: ParsedRow, context: str) -> dict:
    """Result for a test that is read but not compared with any range (always Check)."""
    a = ANALYTES[row.analyte]
    issues = reading_issues(row)
    unit = row.unit
    canonical = (units.to_canonical(row.analyte, row.value, unit)
                 if row.value is not None and unit is not None else None)
    reason = HORMONE_REASON if context == "hormone" else CRP_UNCLEAR_REASON
    return {
        "name": a.name,
        "value": row.value_text or "?",
        "unit": unit or row.unit_text,
        "lo": None,
        "hi": None,
        "v": row.value,
        "range": "No range applied",
        "status": CHECK,
        "read": READ_UNCERTAIN if issues else READ_OK,
        "note": context_note(row.analyte, context, reading_uncertain=bool(issues)),
        "analyte": row.analyte,
        "printed_name": row.printed_name,
        "printed_unit": row.unit_text,
        "value_conf": row.value_conf,
        "flag": row.flag,
        "canonical_value": canonical,
        "canonical_unit": a.canonical_unit,
        "computed_status": None,
        "range_source": None,
        "range_source_label": "No range applied",
        "source_url": "",
        "check_reasons": issues + [reason],
        "context_check": context,
    }


def prints_flags(rows: list[ParsedRow]) -> bool:
    """Whether the report has a flag column: some row is marked H, L or "Normal"."""
    return any(r.flag or r.flag_normal for r in rows)


def analyze(image, age: float | None, sex: str | None, options: Options = DEFAULT_OPTIONS) -> list[dict]:
    """Read a lab report image and compare every recognized test with its reference range."""
    ocr = read_words(image, options.preprocess)
    rows = parse_words(ocr.words)
    flag_column = prints_flags(rows)
    return [evaluate_row(r, age, normalize_sex(sex), options, flag_column) for r in rows]


__all__ = ["analyze", "evaluate_row", "questions_for", "Options", "DEFAULT_OPTIONS", "OK", "CHECK"]
