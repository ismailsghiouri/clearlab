"""'Download summary (PDF)': a printable copy of the Results screen.

UI only: it formats the rows the pipeline already returned and never recomputes a status,
a range or an explanation. Built with fpdf2's core fonts (Latin-1), so text is transliterated
to Latin-1 first (en dash -> '-', superscripts -> '^n', ...).
"""

from __future__ import annotations

import datetime as _dt
import unicodedata

from fpdf import FPDF
from fpdf.fonts import FontFace

ACCENT = (15, 107, 92)
INK = (19, 33, 28)
INK_2 = (51, 67, 61)
MUTED = (85, 101, 95)
LINE = (227, 231, 228)
HEAD_BG = (249, 251, 250)
WARN_BG = (255, 246, 232)
WARN_INK = (92, 58, 16)

# status -> (label, text color, badge background), same palette as the Results screen
STATUS = {
    "low": ("Low", (23, 76, 135), (228, 237, 248)),
    "high": ("High", (138, 58, 6), (251, 235, 221)),
    "ok": ("Normal", (10, 77, 66), (227, 240, 236)),
    "check": ("Check", (94, 78, 12), (247, 240, 210)),
}

DISCLAIMER = ("These explanations are not a diagnosis. A value within range does not guarantee that all "
              "is well, and a value out of range is not necessarily serious. Talk to your doctor.")

_SUPERSCRIPTS = str.maketrans({"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5",
                               "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9", "⁻": "-"})
_REPLACE = {"–": "-", "—": "-", "−": "-", "‐": "-", "≤": "<=", "≥": ">=", "’": "'", "‘": "'",
            "“": '"', "”": '"', "…": "...", "•": "-", " ": " ", " ": " "}


def to_latin1(text: object) -> str:
    """Make text printable with the PDF core fonts without changing its meaning."""
    out = []
    for ch in str(text if text is not None else ""):
        if ch in _REPLACE:
            out.append(_REPLACE[ch])
        elif ch in "⁰¹²³⁴⁵⁶⁷⁸⁹⁻":
            # keep exponents explicit: 10⁹/L -> 10^9/L (never "109/L")
            if not out or not out[-1].startswith("^"):
                out.append("^")
            out[-1] += ch.translate(_SUPERSCRIPTS)
        else:
            try:
                ch.encode("latin-1")
                out.append(ch)
            except UnicodeEncodeError:
                base = unicodedata.normalize("NFKD", ch).encode("latin-1", "ignore").decode("latin-1")
                out.append(base or "?")
    return "".join(out)


def headline(results: list[dict]) -> str:
    total = len(results)
    n_out = sum(r.get("status") in ("low", "high") for r in results)
    if n_out == 0:
        return f"All {total} values are within range"
    return f"{n_out} of {total} values {'is' if n_out == 1 else 'are'} out of range"


def _profile_line(profile: dict | None) -> str:
    if not profile or not profile.get("age") or not profile.get("sex"):
        return ""
    return f"{profile['sex']}, {int(profile['age'])} years old"


class _Doc(FPDF):
    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Helvetica", size=8)
        self.set_text_color(*MUTED)
        self.cell(0, 5, "ClearLab summary - not a diagnosis. Talk to your doctor.", align="L")
        self.cell(0, 5, f"Page {self.page_no()} of {{nb}}", align="R")


def build_summary_pdf(results: list[dict], *, profile: dict | None = None,
                      questions: list[str] | None = None, is_sample: bool = False,
                      today: _dt.date | None = None) -> bytes:
    """Return the PDF bytes of the summary of one analyzed report."""
    t = to_latin1
    today = today or _dt.date.today()
    pdf = _Doc(format="A4")
    pdf.set_margins(18, 16, 18)
    pdf.set_auto_page_break(True, margin=20)
    pdf.set_title("ClearLab summary")
    pdf.set_creator("ClearLab")
    pdf.add_page()
    w = pdf.epw

    # ---- header
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(*ACCENT)
    pdf.cell(w / 2, 9, "ClearLab")
    pdf.set_font("Helvetica", size=9)
    pdf.set_text_color(*MUTED)
    pdf.cell(w / 2, 9, f"Created {today.isoformat()}", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*LINE)
    pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.l_margin + w, pdf.get_y() + 1)
    pdf.ln(5)

    source = "Sample report (fictional data)" if is_sample else "Your report"
    profile_line = _profile_line(profile)
    pdf.set_font("Helvetica", size=10)
    pdf.cell(w, 5, t(f"{source} - {profile_line}" if profile_line else source),
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(*INK)
    pdf.cell(w, 9, t(headline(results)), new_x="LMARGIN", new_y="NEXT")
    n = {k: sum(r.get("status") == k for r in results) for k in STATUS}
    pdf.set_font("Helvetica", size=10)
    pdf.set_text_color(*INK_2)
    pdf.cell(w, 6, f"Below range: {n['low']}    Above range: {n['high']}    "
                   f"Check on your report: {n['check']}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # ---- results table (one row per test, the explanation spans the row below it)
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*INK)
    pdf.cell(w, 7, "Your results", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    pdf.set_font("Helvetica", size=9)
    pdf.set_draw_color(*LINE)
    pdf.set_line_width(0.2)
    head = FontFace(emphasis="BOLD", color=MUTED, fill_color=HEAD_BG)
    with pdf.table(col_widths=(30, 18, 34, 14), text_align=("LEFT", "LEFT", "LEFT", "CENTER"),
                   headings_style=head, line_height=5, padding=(1.6, 2), borders_layout="HORIZONTAL_LINES",
                   first_row_as_headings=True) as table:
        table.row(("Test", "Your value", "Reference range", "Status"))
        for r in results:
            label, color, bg = STATUS.get(r.get("status"), STATUS["check"])
            row = table.row()
            read = r.get("read") or ""
            row.cell(t(f"{r.get('name', '')}\n{read}"),
                     style=FontFace(color=INK))
            row.cell(t(f"{r.get('value', '')} {r.get('unit', '') or ''}".strip()),
                     style=FontFace(emphasis="BOLD", color=color if r.get("status") in ("low", "high") else INK))
            src = r.get("range_source_label") or ""
            rng = r.get("range") or ""
            row.cell(t(f"{rng}\nSource: {src}" if src else rng), style=FontFace(color=INK_2))
            row.cell(label, style=FontFace(emphasis="BOLD", color=color, fill_color=bg))
            if r.get("note"):
                table.row().cell(t(r["note"]), colspan=4, style=FontFace(color=INK_2, size_pt=8.5))
    pdf.ln(5)

    # ---- questions + how it was read
    def section(title: str) -> None:
        if pdf.get_y() > pdf.h - 40:
            pdf.add_page()
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(*INK)
        pdf.cell(w, 7, title, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", size=10)
        pdf.set_text_color(*INK_2)

    if questions:
        section("Questions to ask your doctor")
        for q in questions:
            pdf.multi_cell(w, 5, t(f"-  {q}"), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

    section("How ClearLab read your report")
    n_lab = sum(r.get("range_source") == "lab" for r in results)
    n_cited = sum(r.get("range_source") == "abim" for r in results)
    text = f"{len(results)} tests recognized. "
    if n_lab or n_cited:
        text += (f"{n_lab} reference ranges were taken from your lab's own report and {n_cited} from "
                 "published ABIM ranges for your age and sex; every comparison is computed, not done by AI. ")
    else:
        text += "Reference ranges come from published sources for your age and sex, not from AI. "
    text += "When a value is hard to read, it is marked Check so you can compare it with your report."
    pdf.multi_cell(w, 5, t(text), new_x="LMARGIN", new_y="NEXT")
    urls = sorted({(r.get("range_source_label") or "", r.get("source_url") or "")
                   for r in results if r.get("source_url")})
    if urls:
        pdf.ln(2)
        pdf.set_font("Helvetica", size=8.5)
        for label, url in urls:
            pdf.multi_cell(w, 4.5, t(f"{label}: {url}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    # ---- disclaimer
    pdf.set_fill_color(*WARN_BG)
    pdf.set_text_color(*WARN_INK)
    pdf.set_font("Helvetica", size=10)
    pdf.multi_cell(w, 5.5, t(DISCLAIMER), fill=True, padding=4, align="L", new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())
