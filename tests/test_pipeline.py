import pytest

from clearlab import pipeline
from clearlab.parse import ParsedRow
from clearlab.pipeline import evaluate_row


def row(**kw) -> ParsedRow:
    base = dict(analyte="hemoglobin", printed_name="Hemoglobin", name_score=100.0, line_text="",
                value=10.9, value_text="10.9", value_conf=95.0, unit="g/dL", unit_text="g/dL",
                unit_conf=95.0, unit_exact=True)
    base.update(kw)
    return ParsedRow(**base)


def test_cited_range_used_without_printed_range():
    r = evaluate_row(row(), 34, "female")
    assert r["status"] == "low" and r["range_source"] == "abim"
    assert r["source_url"].startswith("https://") and r["read"] == pipeline.READ_OK
    assert (r["lo"], r["hi"]) == (12, 16)


def test_printed_range_takes_priority():
    # Lab range 10.0-15.0 g/dL: 10.9 is within it (but below the ABIM female range).
    r = evaluate_row(row(range_low=10.0, range_high=15.0, range_text="10.0 - 15.0", range_conf=95), 34, "female")
    assert r["range_source"] == "lab" and r["status"] == "ok"
    assert r["range"] == "10.0 – 15.0 g/dL"


def test_low_confidence_printed_range_falls_back():
    r = evaluate_row(row(range_low=10.0, range_high=15.0, range_text="10.0 - 15.0", range_conf=20), 34, "female")
    assert r["range_source"] == "abim" and r["status"] == "low"


def test_implausible_printed_range_falls_back():
    # "120 - 160" read in g/dL is a misread (that is g/L): not trusted.
    r = evaluate_row(row(range_low=120, range_high=160, range_text="120 - 160", range_conf=95), 34, "female")
    assert r["range_source"] == "abim"


@pytest.mark.parametrize("kw, reason", [
    (dict(value_conf=20.0), "value read with low confidence"),
    (dict(unit=None, unit_text="$0"), "unit not recognized"),
    (dict(unit=None, unit_text=""), "unit missing"),
    (dict(value=109.0, value_text="109"), "value implausible for this test"),
    (dict(unit_exact=False), "unit read approximately"),
])
def test_check_reasons(kw, reason):
    r = evaluate_row(row(**kw), 34, "female")
    assert r["status"] == "check" and reason in r["check_reasons"]


def test_approximate_unit_corroborated_by_printed_range():
    r = evaluate_row(row(unit_exact=False, range_low=12.0, range_high=16.0, range_text="12.0-16.0",
                         range_conf=95), 34, "female")
    assert r["status"] == "low" and r["check_reasons"] == []


def test_minor_gets_check():
    r = evaluate_row(row(), 15, "female")
    assert r["status"] == "check" and r["range_source"] is None and r["lo"] is None
    assert "adults" in r["note"]


def test_lab_flag_disagreement_is_check():
    r = evaluate_row(row(value=13.0, value_text="13.0", flag="L"), 34, "female")
    assert r["status"] == "check" and "lab flag disagrees" in r["check_reasons"]
    # On a report that prints flags, an unflagged row the pipeline finds abnormal is also checked.
    r = evaluate_row(row(), 34, "female", flag_column=True)
    assert r["status"] == "check"


def test_decimal_shift_guard():
    # WBC 79 (x10^3/uL) is >5x the upper limit, and 7.9 is in range: likely a lost decimal point.
    wbc = dict(analyte="wbc", printed_name="WBC", unit="10^3/µL", unit_text="10^3/µL")
    r = evaluate_row(row(value=79.0, value_text="79", **wbc), 40, "male")
    assert r["status"] == "check" and "possible misplaced decimal point" in r["check_reasons"]
    assert r["read"] == pipeline.READ_UNCERTAIN
    # Hemoglobin 1.2 g/dL: below 1/5 of the lower limit, and 12 is within the female range.
    r = evaluate_row(row(value=1.2, value_text="1.2"), 34, "female")
    assert "possible misplaced decimal point" in r["check_reasons"]
    # Far above the range, but /10 is still far above: a genuine value, not a shifted decimal.
    r = evaluate_row(row(value=900.0, value_text="900", **wbc), 40, "male")
    assert "possible misplaced decimal point" not in r["check_reasons"]
    # Moderately high values are not affected.
    r = evaluate_row(row(value=14.0, value_text="14.0", **wbc), 40, "male")
    assert r["status"] == "high"


def test_decimal_shift_guard_skipped_when_the_lab_confirms_the_value():
    alt = dict(analyte="alt", printed_name="ALT", unit="U/L", unit_text="U/L")
    # ALT 206 without flag or printed range: could be 20.6 with a lost decimal point.
    r = evaluate_row(row(value=206.0, value_text="206", **alt), 40, "male")
    assert r["status"] == "check"
    # The lab printed an H flag on the same side: the value is confirmed.
    r = evaluate_row(row(value=206.0, value_text="206", flag="H", **alt), 40, "male")
    assert r["status"] == "high"
    # The lab's printed range "10 - 40" uses no decimals either: "206" fits its format.
    printed = dict(range_low=10.0, range_high=40.0, range_text="10 - 40", range_conf=95.0)
    r = evaluate_row(row(value=206.0, value_text="206", **alt, **printed), 40, "male")
    assert r["status"] == "high" and r["range_source"] == pipeline.LAB_SOURCE
    # "79" next to "4.0 - 11.0": the range prints a decimal the value lacks, so still Check.
    wbc = dict(analyte="wbc", printed_name="WBC", unit="10^3/µL", unit_text="10^3/µL",
               range_low=4.0, range_high=11.0, range_text="4.0 - 11.0", range_conf=95.0)
    r = evaluate_row(row(value=79.0, value_text="79", **wbc), 40, "male")
    assert "possible misplaced decimal point" in r["check_reasons"]


def test_explicit_normal_flag_disagreeing_with_range_is_check():
    # A report template prints "Normal" next to a platelet count below its own range.
    plt = dict(analyte="platelets", printed_name="Platelet Count", unit="/mm3", unit_text="cumm",
               range_low=150000.0, range_high=410000.0, range_text="150000 - 410000", range_conf=95.0)
    r = evaluate_row(row(value=20000.0, value_text="20000", flag_normal=True, **plt), 21, "female")
    assert r["status"] == "check" and r["check_reasons"] == ["lab flag disagrees"]


def test_no_check_gating_option():
    r = evaluate_row(row(value_conf=20.0), 34, "female", pipeline.Options(check_gating=False))
    assert r["status"] == "low"


def test_questions_never_empty():
    assert pipeline.questions_for([])
    qs = pipeline.questions_for([evaluate_row(row(), 34, "female")])
    assert "hemoglobin" in qs[0].lower()


def test_end_to_end_on_a_dev_report():
    from clearlab.ocr import OcrUnavailable
    from eval import generate as gen

    splits = gen.split_ids()
    index = next(i for i in range(gen.N_TOTAL) if splits[f"rpt_{i:03d}"] == "dev")  # never a test report
    img, truth, _ = gen.generate_report(index)
    p = truth["patient"]
    try:
        results = pipeline.analyze(img, p["age"], p["sex"])
    except OcrUnavailable:
        pytest.skip("Tesseract not installed")
    got = {r["analyte"] for r in results}
    expected = {r["analyte"] for r in truth["rows"]}
    assert len(got & expected) >= 0.8 * len(expected)
    for r in results:
        assert r["status"] in ("low", "high", "ok", "check")
