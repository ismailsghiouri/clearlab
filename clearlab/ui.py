"""ClearLab UI: the Home and Results screens, built from design/project/*.dc.html.

Static parts reuse the mockup's HTML (with colors swapped for the CSS tokens below).
Inputs are real Streamlit widgets. Navigation lives in st.session_state["screen"].
Reading the report is delegated to clearlab.pipeline.
"""

from __future__ import annotations

from html import escape
from urllib.parse import quote

import streamlit as st

from clearlab.ocr import OcrUnavailable
from clearlab.pipeline import analyze
from clearlab.questions import questions_for
from clearlab.sample_data import sample_report
from clearlab.summary_pdf import build_summary_pdf

# --------------------------------------------------------------------------- tokens + global CSS

GLOBAL_CSS = """
<style>
:root {
  --cl-bg: #F6F7F5;
  --cl-surface: #FFFFFF;
  --cl-surface-2: #F9FBFA;
  --cl-ink: #13211C;
  --cl-ink-2: #33433D;
  --cl-ink-3: #3F4F49;
  --cl-muted: #55655F;
  --cl-muted-2: #4A5A54;
  --cl-line: #E3E7E4;
  --cl-line-soft: #EEF1EF;
  --cl-field: #C9D3CE;
  --cl-dash: #B9C6C0;
  --cl-accent: #0F6B5C;
  --cl-accent-dark: #0A4D42;
  --cl-accent-soft: #E3F0EC;
  --cl-range: #CFE3DC;
  --cl-low: #1D5FA8;      --cl-low-bg: #E4EDF8;   --cl-low-ink: #174C87;
  --cl-high: #A8480A;     --cl-high-bg: #FBEBDD;  --cl-high-ink: #8A3A06;
  --cl-check: #6B5A10;    --cl-check-bg: #F7F0D2; --cl-check-ink: #5E4E0C;
  --cl-warn-bg: #FFF6E8;  --cl-warn-line: #F1D9B0; --cl-warn-icon: #8A4B08; --cl-warn-ink: #5C3A10;
  --cl-r-sm: 10px; --cl-r-md: 12px; --cl-r-lg: 14px; --cl-r-xl: 16px;
  --cl-max: 1120px;
  --cl-gutter: 24px;
  --cl-font: Inter, system-ui, sans-serif;
  --cl-display: 'Space Grotesk', sans-serif;
}

/* ---- Streamlit chrome: hide header, toolbar, menu, footer; drop default padding ---- */
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], #MainMenu, footer { display: none !important; }
.stApp { background: var(--cl-bg); color: var(--cl-ink); font-family: var(--cl-font); }
[data-testid="stMainBlockContainer"] { padding: 0 !important; max-width: none !important; }
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] { gap: 0; }

/* ---- HTML blocks from the mockup ---- */
.cl, .cl * { box-sizing: border-box; }
.cl { font-family: var(--cl-font); color: var(--cl-ink); }
.cl h1, .cl h2 { padding: 0; scroll-margin: 0; }
.cl a { color: var(--cl-accent); } .cl a:hover { color: var(--cl-accent-dark); }
.cl-h1 { font-size: 44px; }
.cl-counters { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
@media (max-width: 640px) {
  .cl-h1 { font-size: 34px; }
  .cl-h1.cl-h1-results { font-size: 28px; }
  .cl-counters { grid-template-columns: 1fr; }
}

/* ---- Header bar (full-bleed white, content capped at max width) ---- */
.st-key-cl-header {
  background: var(--cl-surface); border-bottom: 1px solid var(--cl-line);
  padding: 16px max(var(--cl-gutter), calc((100% - var(--cl-max)) / 2 + var(--cl-gutter)));
  gap: 16px; flex-wrap: wrap;
}
.st-key-cl-header-actions { gap: 8px; flex-wrap: wrap; }

/* ---- Page wrappers ---- */
.st-key-cl-home-main, .st-key-cl-results-main {
  max-width: var(--cl-max); margin: 0 auto; width: 100%; box-sizing: border-box;
}
.st-key-cl-home-main { padding: 48px var(--cl-gutter) 64px; gap: 40px; flex-wrap: wrap; align-items: flex-start; }
.st-key-cl-results-main { padding: 40px var(--cl-gutter) 64px; gap: 28px; }
/* children of a horizontal container are wrapped in stLayoutWrapper, which is the real flex item */
[data-testid="stLayoutWrapper"]:has(> .st-key-cl-home-section) { flex: 999 1 560px !important; min-width: 0 !important; }
[data-testid="stLayoutWrapper"]:has(> .st-key-cl-home-aside) { flex: 1 1 300px !important; min-width: 0 !important; }
.st-key-cl-home-section, .st-key-cl-home-aside { width: 100%; min-width: 0; }
.st-key-cl-home-section { gap: 24px; }
.st-key-cl-home-aside { gap: 16px; }
@media (max-width: 640px) { .st-key-cl-home-main { padding-top: 32px; } }

/* ---- Upload card ---- */
.st-key-cl-card {
  background: var(--cl-surface); border: 1px solid var(--cl-line); border-radius: var(--cl-r-xl);
  padding: 24px; gap: 20px;
}
.st-key-cl-drop {
  border: 2px dashed var(--cl-dash); border-radius: var(--cl-r-md); background: var(--cl-surface-2);
  padding: 32px 24px 24px; gap: 12px; align-items: center; text-align: center;
}
.st-key-cl-drop [data-testid="stFileUploader"], .st-key-cl-drop [data-testid="stCameraInput"] { width: 100%; }
.st-key-cl-drop [data-testid="stFileUploaderDropzone"] {
  background: transparent; border: 0; padding: 0; justify-content: center;
}
.st-key-cl-drop [data-testid="stFileUploaderDropzoneInstructions"] { display: none; }
.st-key-cl-drop [data-testid="stFileUploaderDropzone"] button {
  height: 44px; padding: 0 16px; border-radius: var(--cl-r-sm); font-weight: 600;
}
[data-testid="stWidgetLabel"] p { font-size: 14px; font-weight: 600; color: var(--cl-ink); }
.st-key-cl-card [data-testid="stNumberInputContainer"], .st-key-sex [role="group"] {
  height: 44px; background: var(--cl-surface); border-color: var(--cl-field); border-radius: var(--cl-r-sm);
}
.st-key-cl-card input { font-size: 16px; background: var(--cl-surface); color: var(--cl-ink); }
.st-key-age [data-testid="stNumberInputStepUp"], .st-key-age [data-testid="stNumberInputStepDown"] { display: none; }
.st-key-cl-actions { gap: 12px; flex-wrap: wrap; align-items: center; }

/* ---- Buttons ---- */
.stApp button[kind="primary"] { font-weight: 600; }
.stApp button[kind="primary"]:hover { background: var(--cl-accent-dark); border-color: var(--cl-accent-dark); }
.st-key-analyze button { height: 48px; padding: 0 24px; border-radius: var(--cl-r-md); }
.st-key-analyze button p, .st-key-new_report button p { font-size: 16px; font-weight: 600; }
.st-key-new_report button p, .st-key-download button p { font-size: 14px; }
.st-key-new_report button, .st-key-download button { height: 44px; padding: 0 16px; }
.st-key-download button { background: var(--cl-surface); }
.st-key-download button p { font-weight: 600; color: var(--cl-ink); }
/* tertiary buttons styled as the mockup's links */
.st-key-hdr_sample button, .st-key-use_sample button { padding: 12px 4px; min-height: 0; }
.st-key-hdr_sample button p, .st-key-use_sample button p {
  font-size: 15px; font-weight: 600; color: var(--cl-accent); text-decoration: underline;
}
.st-key-hdr_sample button:hover p, .st-key-use_sample button:hover p { color: var(--cl-accent-dark); }

/* ---- Results card + filter ---- */
.st-key-cl-results-card {
  background: var(--cl-surface); border: 1px solid var(--cl-line); border-radius: var(--cl-r-xl);
  overflow: hidden; gap: 0;
}
.st-key-cl-results-head {
  padding: 16px 20px; border-bottom: 1px solid var(--cl-line); gap: 12px; flex-wrap: wrap;
}
.st-key-results_filter [role="radiogroup"] {
  background: var(--cl-line-soft); border-radius: 999px; padding: 4px; gap: 4px; flex-wrap: nowrap;
}
.st-key-results_filter button {
  border: 0 !important; border-radius: 999px !important; min-height: 36px; padding: 8px 16px;
  background: transparent !important; box-shadow: none;
}
.st-key-results_filter button p { font-size: 14px; font-weight: 600; color: var(--cl-muted-2); }
.st-key-results_filter button[aria-checked="true"] {
  background: var(--cl-surface) !important; box-shadow: 0 1px 2px rgba(0,0,0,0.12);
}
.st-key-results_filter button[aria-checked="true"] p { color: var(--cl-ink); }
</style>
"""

# --------------------------------------------------------------------------- shared HTML

def _icon(paths: str, size: int, stroke: str, width: float = 2, style: str = "") -> str:
    """Mockup icon as an <img> data URI: st.html's sanitizer strips inline <svg> elements."""
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="{stroke}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{paths}</svg>'
    )
    return (f'<img alt="" aria-hidden="true" width="{size}" height="{size}" '
            f'src="data:image/svg+xml,{quote(svg)}" style="display: block; {style}">')


LOGO_SVG = _icon('<path d="M3 12h4l2-6 4 12 2-6h6"/>', 20, "#FFFFFF", 2.2)

LOGO_HTML = f"""
<div class="cl" style="display: flex; align-items: center; gap: 10px">
  <div style="width: 36px; height: 36px; border-radius: 10px; background: var(--cl-accent); display: flex; align-items: center; justify-content: center">{LOGO_SVG}</div>
  <span style="font-family: var(--cl-display); font-weight: 700; font-size: 22px; letter-spacing: -0.02em">ClearLab</span>
</div>
"""

WARN_ICON = _icon('<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.5"/>', 20, "#8A4B08",
                  style="flex: none; margin-top: 2px")


def _disclaimer(text: str) -> str:
    return f"""
<div class="cl" style="display: flex; gap: 12px; align-items: flex-start; background: var(--cl-warn-bg); border: 1px solid var(--cl-warn-line); border-radius: 12px; padding: 16px">
  {WARN_ICON}
  <p style="margin: 0; font-size: 14px; line-height: 1.5; color: var(--cl-warn-ink)">{text}</p>
</div>
"""


def inject_css() -> None:
    """Inject the global CSS block (tokens + Streamlit overrides). Call once per run."""
    st.html(GLOBAL_CSS)


def _go(screen: str, report: dict | None = None) -> None:
    st.session_state["screen"] = screen
    if report is not None:
        st.session_state["report"] = report
    st.session_state.pop("home_notice", None)


def _load_sample() -> None:
    _go("results", sample_report())


# --------------------------------------------------------------------------- Home

HERO_HTML = """
<div class="cl" style="display: flex; flex-direction: column; gap: 12px">
  <p style="margin: 0; font-size: 14px; font-weight: 600; color: var(--cl-accent); text-transform: uppercase; letter-spacing: 0.08em">Blood test results</p>
  <h1 class="cl-h1" style="margin: 0; font-family: var(--cl-display); font-weight: 600; line-height: 1.1; letter-spacing: -0.02em">Understand your lab results before your appointment.</h1>
  <p style="margin: 0; font-size: 18px; line-height: 1.55; color: var(--cl-ink-3); max-width: 600px">Take a photo of your report. ClearLab reads every value, checks it against the reference range for your age and sex, and explains in plain words what is out of range.</p>
</div>
"""

DROP_HTML = f"""
<div class="cl" style="display: flex; flex-direction: column; align-items: center; gap: 12px; text-align: center">
  {_icon('<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>', 40, "#0F6B5C", 1.8)}
  <span style="font-size: 18px; font-weight: 600">Take a photo or drop your report here</span>
  <span style="font-size: 14px; color: var(--cl-muted)">JPG, PNG or PDF · one page at a time · 10 MB max</span>
</div>
"""

RANGE_HINT_HTML = """
<p class="cl" style="margin: 0; font-size: 13px; line-height: 1.5; color: var(--cl-muted)">Reference ranges for several tests depend on age and sex (hemoglobin, creatinine, ferritin…).</p>
"""


def _step(n: int, title: str, text: str) -> str:
    return f"""
  <li style="background: var(--cl-surface); border: 1px solid var(--cl-line); border-radius: 12px; padding: 16px; display: flex; gap: 14px">
    <span style="flex: none; width: 28px; height: 28px; border-radius: 999px; background: var(--cl-accent-soft); color: var(--cl-accent-dark); font-weight: 600; font-size: 14px; display: flex; align-items: center; justify-content: center">{n}</span>
    <div style="display: flex; flex-direction: column; gap: 4px"><strong style="font-size: 15px">{title}</strong><span style="font-size: 14px; line-height: 1.45; color: var(--cl-muted-2)">{text}</span></div>
  </li>"""


ASIDE_HTML = f"""
<div class="cl" style="display: flex; flex-direction: column; gap: 16px">
  <h2 style="margin: 0; font-family: var(--cl-display); font-size: 20px; font-weight: 600">How it works</h2>
  <ol style="list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 12px">
    {_step(1, "Read", "The text on your photo is extracted, test by test.")}
    {_step(2, "Check", "Each value is converted to a standard unit and compared with published reference ranges.")}
    {_step(3, "Explain", "Out-of-range values are explained in plain words, with questions to ask your doctor.")}
  </ol>
  <div style="display: flex; gap: 10px; align-items: center; padding: 12px 4px; font-size: 13px; color: var(--cl-muted-2)">
    {_icon('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>', 18, "#4A5A54", style="flex: none")}
    <span>Your photo is processed, then deleted. Nothing is stored.</span>
  </div>
</div>
"""


def _is_mobile() -> bool:
    ua = (st.context.headers.get("User-Agent") or "").lower()
    return any(k in ua for k in ("mobi", "android", "iphone", "ipad"))


def _analyze() -> None:
    upload = st.session_state.get("report_photo") or st.session_state.get("report_file")
    if not upload:
        st.session_state["home_notice"] = ("warning", "Add a photo or PDF of your report first.")
        return
    age, sex = st.session_state.get("age"), st.session_state.get("sex")
    try:
        results = analyze(upload, age, sex)
    except OcrUnavailable:
        st.session_state["home_notice"] = (
            "warning", "The text reader (Tesseract) is not available on this server. Try the sample report.")
        return
    except Exception:  # noqa: BLE001 - an unreadable file must not crash the app
        st.session_state["home_notice"] = (
            "warning", "This file could not be opened as an image. Please upload a JPG, PNG or PDF.")
        return
    if not results:
        st.session_state["home_notice"] = (
            "warning",
            "No test results were recognized on this photo. Make sure the table of results is sharp, "
            "well lit and fills most of the photo, then try again.",
        )
        return
    _go("results", {
        "results": results,
        "profile": {"age": age, "sex": sex},
        "questions": questions_for(results),
        "is_sample": False,
    })


def render_home() -> None:
    """Home screen: hero, upload card (real widgets), disclaimer and 'How it works'."""
    with st.container(horizontal=True, key="cl-header", vertical_alignment="center",
                      horizontal_alignment="distribute", gap=None):
        st.html(LOGO_HTML, width="content")
        st.button("Try a sample report", key="hdr_sample", type="tertiary", on_click=_load_sample)

    with st.container(horizontal=True, key="cl-home-main", gap=None):
        with st.container(key="cl-home-section", gap=None):
            st.html(HERO_HTML)

            with st.container(key="cl-card", gap=None):
                with st.container(key="cl-drop", gap=None):
                    st.html(DROP_HTML)
                    st.file_uploader(
                        "Report photo or PDF", type=["jpg", "jpeg", "png", "pdf"], key="report_file",
                        max_upload_size=10, label_visibility="collapsed",
                    )
                    if _is_mobile() and st.toggle("Use my camera", key="use_camera"):
                        st.camera_input("Take a photo of your report", key="report_photo",
                                        label_visibility="collapsed")

                col_age, col_sex = st.columns(2, gap="small")
                with col_age:
                    st.number_input("Age", min_value=1, max_value=110, value=None, step=1,
                                    placeholder="e.g. 34", key="age")
                with col_sex:
                    st.selectbox("Sex", ["Female", "Male"], key="sex")
                st.html(RANGE_HINT_HTML)

                with st.container(horizontal=True, key="cl-actions", vertical_alignment="center", gap=None):
                    st.button("Analyze my report", key="analyze", type="primary",
                              icon=":material/arrow_forward:", icon_position="right", on_click=_analyze)
                    st.button("Use a sample report instead", key="use_sample", type="tertiary",
                              on_click=_load_sample)

                notice = st.session_state.get("home_notice")
                if notice:
                    kind, text = notice
                    (st.warning if kind == "warning" else st.info)(text)

            st.html(_disclaimer(
                "ClearLab does not diagnose and does not replace your doctor. "
                "It helps you understand your results and prepare your questions."
            ))

        with st.container(key="cl-home-aside", gap=None):
            st.html(ASIDE_HTML)


# --------------------------------------------------------------------------- Results

STATUS_STYLES = {
    "low": {"label": "Low", "badge": "background: var(--cl-low-bg); color: var(--cl-low-ink);",
            "value": "color: var(--cl-low);", "marker": "var(--cl-low)"},
    "high": {"label": "High", "badge": "background: var(--cl-high-bg); color: var(--cl-high-ink);",
             "value": "color: var(--cl-high);", "marker": "var(--cl-high)"},
    "ok": {"label": "Normal", "badge": "background: var(--cl-accent-soft); color: var(--cl-accent-dark);",
           "value": "color: var(--cl-ink);", "marker": "var(--cl-ink)"},
    "check": {"label": "Check", "badge": "background: var(--cl-check-bg); color: var(--cl-check-ink);",
              "value": "color: var(--cl-ink);", "marker": "var(--cl-ink)"},
}

OUT_OF_RANGE = ("low", "high")
GRID = "display: grid; grid-template-columns: 2fr 1.2fr 2.2fr 1.2fr; gap: 16px"


def marker_position(v: float, lo: float, hi: float) -> float:
    """Marker position in % on the range bar: 20% + (v-lo)/(hi-lo)*60%, clamped to [2, 98].

    The reference range occupies 20%–80% of the bar, as in the mockup.
    """
    if hi == lo:
        return 50.0
    return max(2.0, min(98.0, 20 + (v - lo) / (hi - lo) * 60))


def _row_html(r: dict) -> str:
    s = STATUS_STYLES.get(r.get("status"), STATUS_STYLES["check"])
    has_bar = all(r.get(k) is not None for k in ("v", "lo", "hi"))
    pos = marker_position(float(r["v"]), float(r["lo"]), float(r["hi"])) if has_bar else 50.0
    bar_html = f"""<div style="position: relative; height: 8px; border-radius: 999px; background: var(--cl-line-soft)">
        <div style="position: absolute; top: 0; bottom: 0; left: 20%; width: 60%; border-radius: 999px; background: var(--cl-range)"></div>
        <div style="position: absolute; top: -4px; width: 4px; height: 16px; border-radius: 2px; margin-left: -2px; left: {pos:.1f}%; background: {s["marker"]};"></div>
      </div>""" if has_bar else ""
    source_label = r.get("range_source_label")
    source_html = ""
    if source_label:
        url = r.get("source_url") or ""
        label = (f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener">{escape(source_label)}</a>'
                 if url else escape(source_label))
        source_html = f'<span style="font-size: 12px; color: var(--cl-muted)">Range source: {label}</span>'
    note = r.get("note") or ""
    note_html = (
        f'<p style="margin: 0; font-size: 14px; line-height: 1.55; color: var(--cl-ink-2); background: var(--cl-bg); '
        f'border-radius: 10px; padding: 12px 14px">{escape(note)}</p>'
        if note else ""
    )
    return f"""
<div style="border-top: 1px solid var(--cl-line-soft); padding: 16px 20px; display: flex; flex-direction: column; gap: 10px">
  <div style="{GRID}; align-items: center">
    <div style="display: flex; flex-direction: column; gap: 2px">
      <span style="font-size: 15px; font-weight: 600">{escape(str(r["name"]))}</span>
      <span style="font-size: 13px; color: var(--cl-muted)">{escape(str(r.get("read", "")))}</span>
    </div>
    <span style="font-family: var(--cl-display); font-size: 18px; font-weight: 600; {s["value"]}">{escape(str(r["value"]))} <span style="font-family: var(--cl-font); font-size: 13px; font-weight: 500; color: var(--cl-muted)">{escape(str(r.get("unit", "")))}</span></span>
    <div style="display: flex; flex-direction: column; gap: 6px">
      {bar_html}
      <span style="font-size: 13px; color: var(--cl-muted)">{escape(str(r.get("range", "")))}</span>
      {source_html}
    </div>
    <span style="justify-self: start; font-size: 13px; font-weight: 600; padding: 6px 10px; border-radius: 999px; {s["badge"]}">{s["label"]}</span>
  </div>
  {note_html}
</div>"""


def _table_html(rows: list[dict]) -> str:
    body = "".join(_row_html(r) for r in rows)
    if not rows:
        body = ('<div style="border-top: 1px solid var(--cl-line-soft); padding: 24px 20px; font-size: 15px; '
                'color: var(--cl-muted)">No values are out of range.</div>')
    return f"""
<div class="cl" style="overflow-x: auto">
  <div style="min-width: 760px">
    <div style="{GRID}; padding: 12px 20px; background: var(--cl-surface-2); font-size: 13px; font-weight: 600; color: var(--cl-muted-2)">
      <span>Test</span><span>Your value</span><span>Reference range</span><span>Status</span>
    </div>
    {body}
  </div>
</div>"""


def _counter(label: str, n: int, color: str) -> str:
    return f"""
  <div style="background: var(--cl-surface); border: 1px solid var(--cl-line); border-radius: 14px; padding: 20px; display: flex; flex-direction: column; gap: 6px">
    <span style="font-size: 14px; color: var(--cl-muted)">{label}</span>
    <span style="font-family: var(--cl-display); font-size: 32px; font-weight: 600; color: {color}">{n}</span>
  </div>"""


def _profile_text(profile: dict | None) -> tuple[str, str]:
    """Return ('Female, 34 years old', 'a 34-year-old woman')."""
    if not profile or not profile.get("age") or not profile.get("sex"):
        return "", "your age and sex"
    age, sex = int(profile["age"]), str(profile["sex"])
    person = "woman" if sex.lower() == "female" else "man"
    return f"{escape(sex)}, {age} years old", f"a {age}-year-old {person}"


def render_results(results: list[dict], *, profile: dict | None = None,
                   questions: list[str] | None = None, is_sample: bool = False) -> None:
    """Results screen. `results` is a list of dicts shaped like the mockup's `data` array:
    name, value, unit, lo, hi, v, range, status ("low" | "high" | "ok" | "check"), read, note.
    """
    total = len(results)
    n_low = sum(r.get("status") == "low" for r in results)
    n_high = sum(r.get("status") == "high" for r in results)
    n_check = sum(r.get("status") == "check" for r in results)
    n_out = n_low + n_high

    with st.container(horizontal=True, key="cl-header", vertical_alignment="center",
                      horizontal_alignment="distribute", gap=None):
        st.html(LOGO_HTML, width="content")
        with st.container(horizontal=True, key="cl-header-actions", width="content", gap=None):
            st.download_button(
                "Download summary (PDF)", key="download",
                data=build_summary_pdf(results, profile=profile, questions=questions, is_sample=is_sample),
                file_name="clearlab-summary.pdf", mime="application/pdf", on_click="ignore",
            )
            st.button("New report", key="new_report", type="primary", on_click=_go, args=("home",))

    with st.container(key="cl-results-main", gap=None):
        profile_line, person = _profile_text(profile)
        source = "Sample report (fictional data)" if is_sample else "Your report"
        subtitle = f"{source} · {profile_line}" if profile_line else source
        if n_out == 0:
            title = f"All {total} values are within range"
        else:
            verb = "is" if n_out == 1 else "are"
            title = f"{n_out} of {total} values {verb} out of range"
        st.html(f"""
<div class="cl" style="display: flex; flex-direction: column; gap: 8px">
  <p style="margin: 0; font-size: 14px; color: var(--cl-muted)">{subtitle}</p>
  <h1 class="cl-h1 cl-h1-results" style="margin: 0; font-family: var(--cl-display); font-weight: 600; font-size: 36px; line-height: 1.15; letter-spacing: -0.02em">{title}</h1>
</div>""")

        st.html(f"""
<div class="cl cl-counters">
  {_counter("Below range", n_low, "var(--cl-low)")}
  {_counter("Above range", n_high, "var(--cl-high)")}
  {_counter("Check on your report", n_check, "var(--cl-check)")}
</div>""")

        with st.container(key="cl-results-card", gap=None):
            with st.container(horizontal=True, key="cl-results-head", vertical_alignment="center",
                              horizontal_alignment="distribute", gap=None):
                st.html('<h2 class="cl" style="margin: 0; padding: 0; font-family: var(--cl-display); '
                        'font-size: 20px; font-weight: 600">Your results</h2>', width="content")
                labels = {"all": f"All ({total})", "out": f"Out of range ({n_out})"}
                choice = st.segmented_control(
                    "Filter", ["all", "out"], default="all", required=True, key="results_filter",
                    format_func=labels.get, label_visibility="collapsed",
                )
            rows = results if choice != "out" else [r for r in results if r.get("status") in OUT_OF_RANGE]
            st.html(_table_html(rows))

        n_lab = sum(r.get("range_source") == "lab" for r in results)
        n_cited = sum(r.get("range_source") == "abim" for r in results)
        if n_lab or n_cited:
            ranges_line = (f"{n_lab} reference ranges were taken from your lab's own report and {n_cited} from "
                           f"published ABIM ranges for {person}; every comparison is computed, not done by AI.")
        else:
            ranges_line = f"Reference ranges come from published sources for {person}, not from AI."
        questions_html = ""
        if questions:
            items = "".join(f"<li>{escape(q)}</li>" for q in questions)
            questions_html = f"""
  <section style="flex: 1 1 420px; min-width: 0; background: var(--cl-surface); border: 1px solid var(--cl-line); border-radius: 16px; padding: 24px; display: flex; flex-direction: column; gap: 14px">
    <h2 style="margin: 0; font-family: var(--cl-display); font-size: 20px; font-weight: 600">Questions to ask your doctor</h2>
    <ul style="margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 10px; font-size: 15px; line-height: 1.5; color: var(--cl-ink-2)">{items}</ul>
  </section>"""
        st.html(f"""
<div class="cl" style="display: flex; flex-wrap: wrap; gap: 20px; align-items: flex-start">
  {questions_html}
  <section style="flex: 1 1 420px; min-width: 0; background: var(--cl-surface); border: 1px solid var(--cl-line); border-radius: 16px; padding: 24px; display: flex; flex-direction: column; gap: 14px">
    <h2 style="margin: 0; font-family: var(--cl-display); font-size: 20px; font-weight: 600">How ClearLab read your report</h2>
    <p style="margin: 0; font-size: 15px; line-height: 1.5; color: var(--cl-ink-2)">{total} tests recognized. {ranges_line} When a value is hard to read, it is flagged so you can check it.</p>
  </section>
</div>""")

        st.html(_disclaimer(
            "These explanations are not a diagnosis. A value within range does not guarantee that all is well, "
            "and a value out of range is not necessarily serious. Talk to your doctor."
        ))
