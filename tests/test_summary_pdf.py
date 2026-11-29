"""The PDF summary reproduces the Results screen rows; it never recomputes them."""

import datetime as dt

import pypdfium2 as pdfium

from clearlab.sample_data import sample_report
from clearlab.summary_pdf import build_summary_pdf, headline, to_latin1


def _text(pdf_bytes: bytes) -> str:
    doc = pdfium.PdfDocument(pdf_bytes)
    return "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))


def test_sample_summary_contains_rows_statuses_and_disclaimer():
    r = sample_report()
    pdf = build_summary_pdf(r["results"], profile=r["profile"], questions=r["questions"],
                            is_sample=True, today=dt.date(2026, 1, 2))
    assert pdf.startswith(b"%PDF")
    text = " ".join(_text(pdf).split())
    assert "Sample report (fictional data) - Female, 34 years old" in text
    assert headline(r["results"]) in text
    for row in r["results"]:
        assert row["name"] in text
        assert row["value"] in text
    for label in ("Low", "High", "Normal", "Check"):
        assert label in text
    assert r["questions"][0] in text
    assert "not a diagnosis" in text
    assert "2026-01-02" in text


def test_empty_and_unknown_fields_do_not_crash():
    rows = [{"name": "Sodium", "value": "140", "unit": "mmol/L", "range": "136 – 145 mmol/L",
             "status": "weird", "read": None, "note": None}]
    assert build_summary_pdf(rows).startswith(b"%PDF")
    assert build_summary_pdf([]).startswith(b"%PDF")


def test_latin1_transliteration_keeps_exponents_explicit():
    assert to_latin1("4.0 – 11.0 ×10⁹/L") == "4.0 - 11.0 ×10^9/L"
    assert to_latin1("x10³/µL ≥ 5") == "x10^3/µL >= 5"
    to_latin1("任意").encode("latin-1")
