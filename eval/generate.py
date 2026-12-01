"""Generate synthetic lab report images with ground-truth JSON.

Every report is fictional: random synthetic patient, random values. Nothing is
derived from real patient data.

Usage (from the repo root):
    python -m eval.generate                 # 150 v1 reports -> eval/data/{dev,test}/
    python -m eval.generate --check         # also verify SHA-256 against eval/expected_manifest.json
    python -m eval.generate --set v2 --check  # 150 v2-layout reports -> eval/data_v2/{dev,test}/
                                              # (checked against eval/expected_manifest_v2.json)
    python -m eval.generate --set v21 --check # 150 reports with the v2.1 tests -> eval/data_v21/{dev,test}/
                                              # (checked against eval/expected_manifest_v21.json)

Output per report: <id>.jpg and <id>.json. The split is fixed by the seed:
50 dev reports (for development) and 100 held-out test reports (evaluation only), per set.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import random
import re
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from clearlab import units
from clearlab.analytes import ANALYTES
from clearlab.reference import classify, range_in_unit, select_range

SEED = 20261205
N_TOTAL = 150
N_DEV = 50
PAGE_W, PAGE_H = 1240, 1754  # A4 at 150 dpi
MARGIN = 80

HERE = Path(__file__).resolve().parent
FONT_DIR = HERE / "fonts"
DEFAULT_OUT = HERE / "data"
EXPECTED_MANIFEST = HERE / "expected_manifest.json"

# Open-licensed fonts vendored in eval/fonts (DejaVu: Bitstream Vera license; STIX: OFL).
FONTS = {
    "dejavu-sans": ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    "dejavu-serif": ("DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf"),
    "dejavu-mono": ("DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf"),
    "stix": ("STIXGeneral.ttf", "STIXGeneralBol.ttf"),
}

LAYOUTS = ("table", "table_flag", "sectioned", "leader")

LAB_NAMES = (
    "Synthetic Clinical Laboratory",
    "Demo Pathology Services",
    "Sample Medical Lab",
    "Example Diagnostics Center",
)

PANELS: dict[str, tuple[str, ...]] = {
    "CBC": ("hemoglobin", "hematocrit", "rbc", "wbc", "platelets", "mcv"),
    "Iron": ("ferritin", "iron"),
    "Glucose": ("glucose", "hba1c"),
    "Lipids": ("total_cholesterol", "ldl", "hdl", "triglycerides"),
    "Kidney": ("creatinine", "urea_or_bun"),
    "Liver": ("alt", "ast", "ggt", "bilirubin"),
    "Thyroid": ("tsh", "ft4"),
}

SECTION_TITLES = {
    "CBC": "HEMATOLOGY", "Iron": "IRON STUDIES", "Glucose": "GLUCOSE METABOLISM",
    "Lipids": "LIPID PANEL", "Kidney": "RENAL FUNCTION", "Liver": "LIVER FUNCTION",
    "Thyroid": "THYROID FUNCTION",
    # v2.1 panels (never used by the v1 or v2 reports)
    "Electrolytes": "ELECTROLYTES", "Minerals": "MINERALS", "Vitamins": "VITAMINS",
    "Inflammation": "INFLAMMATION MARKERS", "Sex hormones": "REPRODUCTIVE HORMONES",
}

# Physiologically plausible bounds (canonical units) for sampling synthetic values.
PLAUSIBLE: dict[str, tuple[float, float]] = {
    "hemoglobin": (7.0, 20.0), "hematocrit": (22.0, 60.0), "rbc": (2.5, 7.0),
    "wbc": (1.5, 25.0), "platelets": (50.0, 800.0), "mcv": (60.0, 120.0),
    "ferritin": (3.0, 900.0), "iron": (15.0, 250.0),
    "glucose": (45.0, 300.0), "hba1c": (3.8, 12.0),
    "total_cholesterol": (110.0, 320.0), "ldl": (40.0, 250.0), "hdl": (20.0, 100.0),
    "triglycerides": (35.0, 600.0),
    "creatinine": (0.3, 4.0), "bun": (3.0, 60.0), "urea": (1.0, 20.0),
    "alt": (5.0, 250.0), "ast": (5.0, 250.0), "ggt": (5.0, 300.0), "bilirubin": (0.1, 4.0),
    "tsh": (0.02, 15.0), "ft4": (0.3, 3.5),
}
HIGH_ONLY = {"alt", "ast", "ggt", "bilirubin"}  # low values are not clinically typical here
P_ABNORMAL = 0.3
MIN_ROWS = 5

# Unit systems: first unit is preferred, others are alternatives seen in that system.
UNIT_SYSTEMS: dict[str, dict[str, tuple[str, ...]]] = {
    "conventional": {
        "hemoglobin": ("g/dL",), "hematocrit": ("%",), "rbc": ("10^6/µL", "million/µL"),
        "wbc": ("10^3/µL", "K/µL", "/µL"), "platelets": ("10^3/µL", "K/µL"), "mcv": ("fL",),
        "ferritin": ("ng/mL",), "iron": ("µg/dL",), "glucose": ("mg/dL",), "hba1c": ("%",),
        "total_cholesterol": ("mg/dL",), "ldl": ("mg/dL",), "hdl": ("mg/dL",),
        "triglycerides": ("mg/dL",), "creatinine": ("mg/dL",), "bun": ("mg/dL",),
        "urea": ("mg/dL",), "alt": ("U/L", "IU/L"), "ast": ("U/L", "IU/L"), "ggt": ("U/L", "IU/L"),
        "bilirubin": ("mg/dL",), "tsh": ("µIU/mL", "mIU/L"), "ft4": ("ng/dL",),
    },
    "si": {
        "hemoglobin": ("g/L", "mmol/L"), "hematocrit": ("L/L", "%"), "rbc": ("10^12/L",),
        "wbc": ("10^9/L",), "platelets": ("10^9/L",), "mcv": ("fL",), "ferritin": ("µg/L",),
        "iron": ("µmol/L",), "glucose": ("mmol/L",), "hba1c": ("mmol/mol", "%"),
        "total_cholesterol": ("mmol/L",), "ldl": ("mmol/L",), "hdl": ("mmol/L",),
        "triglycerides": ("mmol/L",), "creatinine": ("µmol/L",), "bun": ("mmol/L",),
        "urea": ("mmol/L",), "alt": ("U/L", "µkat/L"), "ast": ("U/L", "µkat/L"),
        "ggt": ("U/L", "µkat/L"), "bilirubin": ("µmol/L",), "tsh": ("mIU/L", "mU/L"),
        "ft4": ("pmol/L",),
    },
    "mass_per_litre": {
        "hemoglobin": ("g/dL", "g/L"), "hematocrit": ("%",), "rbc": ("T/L",),
        "wbc": ("G/L",), "platelets": ("G/L",), "mcv": ("fL", "µm3"), "ferritin": ("ng/mL", "µg/L"),
        "iron": ("µmol/L", "µg/dL"), "glucose": ("g/L", "mmol/L"), "hba1c": ("%",),
        "total_cholesterol": ("g/L", "mmol/L"), "ldl": ("g/L", "mmol/L"), "hdl": ("g/L", "mmol/L"),
        "triglycerides": ("g/L", "mmol/L"), "creatinine": ("mg/L", "µmol/L"), "bun": ("mg/dL",),
        "urea": ("g/L", "mmol/L"), "alt": ("IU/L", "U/L"), "ast": ("IU/L", "U/L"),
        "ggt": ("IU/L", "U/L"), "bilirubin": ("mg/L", "µmol/L"), "tsh": ("mIU/L", "µIU/mL"),
        "ft4": ("pmol/L", "ng/dL"),
    },
}
P_UNIT_MIX = 0.15  # chance a row uses a unit from another system

# Alternative printed spellings (all must resolve to the same unit).
UNIT_SPELLINGS: dict[str, tuple[str, ...]] = {
    "mg/dL": ("mg/dl",), "µmol/L": ("umol/L", "µmol/l"), "mmol/L": ("mmol/l",),
    "10^9/L": ("x10^9/L", "10*9/L", "x10E9/L"), "10^12/L": ("x10^12/L", "10*12/L"),
    "10^3/µL": ("x10^3/uL", "10^3/uL"), "10^6/µL": ("x10^6/uL", "10^6/uL"),
    "µg/dL": ("ug/dL",), "µg/L": ("ug/L",), "µIU/mL": ("uIU/mL",), "K/µL": ("K/uL",),
    "g/L": ("g/l",), "U/L": ("U/l",),
}
P_SPELLING = 0.3

TWO_DP = {"rbc", "creatinine", "bilirubin", "ft4", "tsh"}
INTEGER = {"alt", "ast", "ggt", "platelets", "ferritin", "iron", "glucose",
           "total_cholesterol", "ldl", "hdl", "triglycerides", "bun"}
PER_UL = {"/µL", "cells/µL", "/mm3", "cells/mm3"}

# Printed test names of the v1 reports, frozen at the git tag eval-freeze: synonyms added later
# to clearlab/analytes.py must not change the v1 reports (checked by expected_manifest.json).
V1_SYNONYMS: dict[str, tuple[str, ...]] = {
    'hemoglobin': ('Hemoglobin', 'Haemoglobin', 'Hb', 'Hgb', 'HGB'),
    'hematocrit': ('Hematocrit', 'Haematocrit', 'Hct', 'HCT', 'PCV', 'Packed cell volume'),
    'rbc': ('Red blood cells', 'Red blood cell count', 'RBC', 'RBC count', 'Erythrocytes', 'Erythrocyte count', 'Red cell count'),
    'wbc': ('White blood cells', 'White blood cell count', 'WBC', 'WBC count', 'Leukocytes', 'Leucocytes', 'Leukocyte count', 'White cell count', 'Total leukocyte count'),
    'platelets': ('Platelets', 'Platelet count', 'PLT', 'Thrombocytes', 'Thrombocyte count'),
    'mcv': ('MCV', 'Mean corpuscular volume', 'Mean cell volume'),
    'ferritin': ('Ferritin', 'Serum ferritin', 'Ferritin, serum'),
    'iron': ('Serum iron', 'Iron', 'Iron, serum', 'Fe'),
    'glucose': ('Fasting glucose', 'Glucose', 'Glucose, fasting', 'Fasting blood glucose', 'Fasting plasma glucose', 'FBG', 'FPG', 'Blood glucose', 'Glycemia'),
    'hba1c': ('HbA1c', 'Hemoglobin A1c', 'Haemoglobin A1c', 'A1C', 'Glycated hemoglobin', 'Glycated haemoglobin', 'Glycosylated hemoglobin'),
    'total_cholesterol': ('Total cholesterol', 'Cholesterol', 'Cholesterol, total', 'CHOL', 'TC'),
    'ldl': ('LDL cholesterol', 'LDL', 'LDL-C', 'LDL-cholesterol', 'Cholesterol, LDL', 'Low-density lipoprotein'),
    'hdl': ('HDL cholesterol', 'HDL', 'HDL-C', 'HDL-cholesterol', 'Cholesterol, HDL', 'High-density lipoprotein'),
    'triglycerides': ('Triglycerides', 'Triglyceride', 'TG', 'TRIG'),
    'creatinine': ('Creatinine', 'Serum creatinine', 'Creatinine, serum', 'CREA', 'Creat'),
    'bun': ('Blood urea nitrogen', 'BUN', 'Urea nitrogen', 'Urea nitrogen, blood'),
    'urea': ('Urea', 'Serum urea', 'Blood urea', 'Urea, serum'),
    'alt': ('ALT', 'ALAT', 'SGPT', 'GPT', 'Alanine aminotransferase', 'Alanine transaminase'),
    'ast': ('AST', 'ASAT', 'SGOT', 'GOT', 'Aspartate aminotransferase', 'Aspartate transaminase'),
    'ggt': ('GGT', 'Gamma-GT', 'GGTP', 'Gamma-glutamyl transferase', 'Gamma-glutamyltransferase', 'Gamma-glutamyl transpeptidase'),
    'bilirubin': ('Total bilirubin', 'Bilirubin', 'Bilirubin, total', 'T. Bilirubin', 'TBIL'),
    'tsh': ('TSH', 'Thyroid stimulating hormone', 'Thyroid-stimulating hormone', 'Thyrotropin'),
    'ft4': ('Free T4', 'FT4', 'Free thyroxine', 'T4, free', 'Thyroxine, free'),
}


@dataclass
class Row:
    analyte: str
    printed_name: str
    value_text: str
    value: float
    unit_text: str
    unit: str
    canonical_value: float
    canonical_unit: str
    range_text: str
    flag: str
    status: str
    category: str
    flag_text: str | None = None  # v2 only: the flag as printed ("High", "H*", "Normal", ...)

    def to_json(self) -> dict:
        d = {k: v for k, v in self.__dict__.items() if v is not None}
        d["canonical_value"] = round(d["canonical_value"], 6)
        return d


# ----------------------------------------------------------------------------- values

def _decimals(key: str, unit: str, v: float) -> int:
    if key == "hba1c":
        return 0 if unit == "mmol/mol" else 1
    if unit in PER_UL:
        return 0
    av = abs(v)
    if av >= 100:
        return 0
    if av >= 10:
        same_scale = abs(units.to_canonical(key, 1.0, unit) - 1.0) < 1e-9
        return 0 if key in INTEGER and same_scale else 1
    if av >= 1:
        return 2 if key in TWO_DP or key == "hematocrit" and unit == "L/L" else 1
    return 2


def _format_number(v: float, dp: int, decimal_comma: bool) -> str:
    s = f"{v:,.{dp}f}"
    if decimal_comma:
        s = s.replace(",", " ").replace(".", ",")
    return s


def _sample_canonical(rnd: random.Random, key: str, rr, abnormal: bool) -> float:
    pmin, pmax = PLAUSIBLE[key]
    lo = rr.low if rr.low is not None else pmin
    hi = rr.high if rr.high is not None else pmax
    if abnormal:
        dirs = []
        if rr.low is not None and rr.low > pmin and key not in HIGH_ONLY:
            dirs.append("low")
        if rr.high is not None and rr.high < pmax:
            dirs.append("high")
        if dirs:
            u = 0.02 + 0.98 * rnd.random() ** 1.7  # skewed towards mildly abnormal
            if rnd.choice(dirs) == "low":
                return rr.low - (rr.low - pmin) * u
            return rr.high + (pmax - rr.high) * u
    width = hi - lo
    return rnd.triangular(lo + 0.03 * width, hi - 0.03 * width)


def _range_text(rr, unit: str, dp: int, style: str, decimal_comma: bool) -> str:
    low, high = range_in_unit(rr, unit)
    f = lambda x: _format_number(x, dp, decimal_comma)  # noqa: E731
    if style == "bracket":  # v2 only: "[4.0-11.0]", "[<=5.6]"
        if low is None:
            return f"[<={f(high)}]"
        return f"[>={f(low)}]" if high is None else f"[{f(low)}-{f(high)}]"
    if low is None:
        return f"< {f(high)}"
    if high is None:
        return f"{'>=' if style == 'ascii' else '≥'} {f(low)}"
    sep = {"ascii": " - ", "dash": " – ", "tight": "-"}[style]
    return f"{f(low)}{sep}{f(high)}"


def make_rows(rnd: random.Random, age: int, sex: str, system: str,
              decimal_comma: bool, range_style: str, *,
              unit_systems: dict = UNIT_SYSTEMS, spellings: dict = UNIT_SPELLINGS,
              p_spelling: float = P_SPELLING, names: dict = V1_SYNONYMS,
              bun_systems: tuple[str, ...] = ("conventional",)) -> list[Row]:
    n_panels = rnd.choice((1, 2, 2, 3, 3, 4))
    panels = rnd.sample(list(PANELS), n_panels)
    # At least 5 tests per report: add panels until there are enough.
    while sum(len(PANELS[x]) for x in panels) < MIN_ROWS + 1:
        panels.append(rnd.choice([x for x in PANELS if x not in panels]))
    panels.sort(key=list(PANELS).index)
    rows: list[Row] = []
    for panel in panels:
        keys = list(PANELS[panel])
        if panel == "CBC" and len(panels) > 1 and rnd.random() < 0.4:
            keys = [k for k in keys if rnd.random() < 0.7] or ["hemoglobin"]
            if len(keys) < 3:
                keys = list(PANELS["CBC"][:3])
        for key in keys:
            if key == "urea_or_bun":
                key = "bun" if system in bun_systems else "urea"
            rr = select_range(key, age, sex)
            assert rr is not None, key
            if rnd.random() < P_UNIT_MIX:
                other = rnd.choice([s for s in unit_systems if s != system])
                unit = rnd.choice(unit_systems[other][key])
            else:
                opts = unit_systems[system][key]
                unit = opts[0] if rnd.random() < 0.7 else rnd.choice(opts)
            canon_true = _sample_canonical(rnd, key, rr, rnd.random() < P_ABNORMAL)
            disp = units.from_canonical(key, canon_true, unit)
            dp = _decimals(key, unit, disp)
            value = round(disp, dp)
            # Ground truth is recomputed from the printed (rounded) value.
            canonical = units.to_canonical(key, value, unit)
            status = classify(canonical, rr)
            unit_text = unit
            if unit in spellings and rnd.random() < p_spelling:
                unit_text = rnd.choice(spellings[unit])
            assert units.resolve_unit(key, unit_text) == units.resolve_unit(key, unit)
            r_dp = dp if dp > 0 or unit in PER_UL else _decimals(key, unit, min(
                x for x in range_in_unit(rr, unit) if x is not None))
            rows.append(Row(
                analyte=key,
                printed_name=rnd.choice(names[key]),
                value_text=_format_number(value, dp, decimal_comma),
                value=value,
                unit_text=unit_text,
                unit=unit,
                canonical_value=canonical,
                canonical_unit=units.canonical_unit(key),
                range_text=_range_text(rr, unit, r_dp, range_style, decimal_comma),
                flag={"low": "L", "high": "H"}.get(status, ""),
                status=status,
                category=panel,
            ))
    return rows


# ----------------------------------------------------------------------------- drawing

# v2.1: flag texts drawn slanted when a report prints italic flags.
ITALIC_FLAG_TEXTS = frozenset({"H", "L", "H*", "L*", "High", "Low", "Very High"})
_VALUE_THEN_FLAG = re.compile(r"^([0-9][0-9.,]*) ([HL])$")


class Page:
    def __init__(self, rnd: random.Random, family: str, size: int, paper, ink):
        self.img = Image.new("RGB", (PAGE_W, PAGE_H), paper)
        self.draw = ImageDraw.Draw(self.img)
        reg, bold = FONTS[family]
        self.size = size
        self.font = ImageFont.truetype(str(FONT_DIR / reg), size)
        self.bold = ImageFont.truetype(str(FONT_DIR / bold), size)
        self.big = ImageFont.truetype(str(FONT_DIR / bold), int(size * 1.45))
        self.small = ImageFont.truetype(str(FONT_DIR / reg), int(size * 0.75))
        self.ink = ink
        self.y = MARGIN
        self.line_h = int(size * rnd.uniform(1.45, 1.8))
        # v2.1: when non-zero, H/L flags are drawn slanted (faux italic) by this shear factor.
        self.flag_shear = 0.0

    def width(self, text: str, font=None) -> float:
        return self.draw.textlength(text, font=font or self.font)

    def text(self, x: float, text: str, font=None, y: float | None = None) -> None:
        y = self.y if y is None else y
        font = font or self.font
        if self.flag_shear:
            m = _VALUE_THEN_FLAG.match(text)
            if text.strip() in ITALIC_FLAG_TEXTS:
                self._slanted(x, y, text, font)
                return
            if m:  # "4.63 H": the value upright, the flag slanted
                self.draw.text((x, y), m.group(1), font=font, fill=self.ink)
                self._slanted(x + self.width(m.group(1) + " ", font), y, m.group(2), font)
                return
        self.draw.text((x, y), text, font=font, fill=self.ink)

    def _slanted(self, x: float, y: float, text: str, font) -> None:
        """Draw text slanted to the right (faux italic, as many report systems print flags)."""
        w = int(self.width(text, font)) + self.size
        h = int(self.size * 1.6)
        layer = Image.new("L", (w, h), 0)
        ImageDraw.Draw(layer).text((self.size * 0.3, 0), text, font=font, fill=255)
        s = self.flag_shear
        # Affine map output -> input: x_in = x_out + s * (y_out - baseline): the top leans right.
        base = self.size * 0.8
        layer = layer.transform((w, h), Image.AFFINE, (1, s, -s * base, 0, 1, 0), resample=Image.BICUBIC)
        ink = Image.new("RGB", (w, h), self.ink)
        self.img.paste(ink, (int(x - self.size * 0.3), int(y)), layer)

    def rule(self, weight: int = 2) -> None:
        y = self.y + self.line_h * 0.25
        self.draw.line((MARGIN, y, PAGE_W - MARGIN, y), fill=self.ink, width=weight)
        self.y += self.line_h * 0.6

    def newline(self, k: float = 1.0) -> None:
        self.y += self.line_h * k


def _draw_header(p: Page, rnd: random.Random, rid: str, age: int, sex: str) -> None:
    p.text(MARGIN, rnd.choice(LAB_NAMES), p.big)
    p.newline(1.5)
    p.text(MARGIN, "Synthetic sample report - not a real patient", p.small)
    p.newline(0.9)
    p.rule(3)
    collected = date(2026, 1, 1) + timedelta(days=rnd.randrange(300))
    p.text(MARGIN, f"Patient: SYNTHETIC-{rid[-3:]}")
    p.text(PAGE_W * 0.55, f"Sex: {sex.capitalize()}")
    p.newline()
    p.text(MARGIN, f"Age: {age} years")
    p.text(PAGE_W * 0.55, f"Collected: {collected.isoformat()} 0{rnd.randrange(7, 10)}:{rnd.randrange(60):02d}")
    p.newline()
    p.text(MARGIN, f"Report ID: {rid.upper()}")
    p.newline()
    p.rule(2)
    p.newline(0.3)


def _table(p: Page, header: list[str], cells: list[list[str]], *, grid: bool,
           sections: list[str | None] | None = None) -> None:
    gap = p.size * 1.6
    widths = [max([p.width(h, p.bold)] + [p.width(r[i]) for r in cells]) for i, h in enumerate(header)]
    xs = [MARGIN]
    for w in widths[:-1]:
        xs.append(xs[-1] + w + gap)
    for x, h in zip(xs, header):
        p.text(x, h, p.bold)
    p.newline()
    if grid:
        p.rule(1)
    for i, row in enumerate(cells):
        if sections and sections[i]:
            p.newline(0.4)
            p.text(MARGIN, sections[i], p.bold)
            p.newline()
        for x, c in zip(xs, row):
            p.text(x, c)
        p.newline()
        if grid:
            y = p.y - p.line_h * 0.15
            p.draw.line((MARGIN, y, PAGE_W - MARGIN, y), fill=(200, 200, 200), width=1)


def _draw_body(p: Page, rnd: random.Random, layout: str, rows: list[Row]) -> None:
    grid = rnd.random() < 0.5
    if layout == "table":
        _table(p, ["Test", "Result", "Unit", "Reference range"],
               [[r.printed_name, r.value_text, r.unit_text, r.range_text] for r in rows], grid=grid)
    elif layout == "table_flag":
        _table(p, ["Test", "Result", "Flag", "Unit", "Reference interval"],
               [[r.printed_name, r.value_text, r.flag, r.unit_text, r.range_text] for r in rows],
               grid=grid)
    elif layout == "sectioned":
        sections, prev = [], None
        for r in rows:
            sections.append(SECTION_TITLES[r.category] if r.category != prev else None)
            prev = r.category
        _table(p, ["Analysis", "Result", "Normal values"],
               [[r.printed_name, f"{r.value_text} {r.unit_text}", f"{r.range_text} {r.unit_text}"]
                for r in rows], grid=False, sections=sections)
    elif layout == "leader":
        x_val = MARGIN + max(p.width(r.printed_name) for r in rows) + p.size * 3
        x_rng = x_val + max(p.width(f"{r.value_text} {r.unit_text}") for r in rows) + p.size * 2
        dot = p.width(".")
        for r in rows:
            p.text(MARGIN, r.printed_name)
            x0 = MARGIN + p.width(r.printed_name) + p.size * 0.5
            n = max(0, int((x_val - p.size * 0.5 - x0) / dot))
            p.text(x0, "." * n)
            p.text(x_val, f"{r.value_text} {r.unit_text}", p.bold if r.flag else p.font)
            p.text(x_rng, f"({r.range_text})")
            p.newline()
    else:
        raise ValueError(layout)


def _draw_footer(p: Page) -> None:
    p.newline(1.2)
    p.rule(1)
    p.text(MARGIN, "Values compared with adult reference intervals. Synthetic document for evaluation only.", p.small)
    p.text(PAGE_W - MARGIN - p.width("Page 1 of 1", p.small), "Page 1 of 1", p.small,
           y=PAGE_H - MARGIN)


def _fits(p_size: int, family: str, layout: str, rows: list[Row]) -> bool:
    """Whether the body fits horizontally and vertically at this font size."""
    font = ImageFont.truetype(str(FONT_DIR / FONTS[family][0]), p_size)
    longest = max(font.getlength(f"{r.printed_name}{r.value_text}{r.unit_text}{r.range_text}{r.unit_text}")
                  for r in rows)
    width_ok = longest + p_size * 8 < PAGE_W - 2 * MARGIN
    height_ok = (len(rows) + 18) * p_size * 1.85 < PAGE_H - 2 * MARGIN
    return width_ok and height_ok


# ----------------------------------------------------------------------------- degradation

def degrade(img: Image.Image, rnd: random.Random, nrng: np.random.Generator, paper) -> tuple[Image.Image, dict]:
    severity = rnd.random()
    angle = rnd.uniform(-1.0, 1.0) * (0.3 + 2.7 * severity)
    blur = severity * rnd.uniform(0.0, 2.0)
    noise = 2.0 + 16.0 * severity * rnd.random()
    shade = 0.25 * severity * rnd.random()
    scale = 1.0 - 0.4 * severity * rnd.random()
    quality = int(round(92 - 40 * severity * rnd.random()))

    img = img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=paper)
    if blur > 0.05:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(img, dtype=np.float32)
    h, w = a.shape[:2]
    # Uneven lighting: a linear gradient in a random direction.
    theta = rnd.uniform(0, 2 * np.pi)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    g = (np.cos(theta) * xx / w + np.sin(theta) * yy / h)
    g = (g - g.min()) / (g.max() - g.min() + 1e-9)
    a *= (1.0 - shade * g)[..., None]
    a += nrng.normal(0.0, noise, size=a.shape).astype(np.float32)
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if scale < 0.999:
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    params = {"severity": round(severity, 4), "rotation_deg": round(angle, 3), "blur_radius": round(blur, 3),
              "noise_sigma": round(noise, 3), "shading": round(shade, 4), "scale": round(scale, 4),
              "jpeg_quality": quality}
    return img, params


def photo_degrade(img: Image.Image, rnd: random.Random, nrng: np.random.Generator,
                  paper) -> tuple[Image.Image, dict]:
    """A phone photo of the printed page (v2.1): the page lies on a desk and is shot at an angle.

    Perspective tilt (keystone), in-plane rotation, a gently bent page, the desk visible around
    the page, uneven light with a soft shadow, blur, sensor noise and JPEG compression.
    """
    import cv2

    w, h = img.size
    tilt = rnd.uniform(0.02, 0.09)  # keystone: one edge shorter by this share of the width
    side = rnd.choice(("top", "bottom", "left", "right"))
    angle = rnd.uniform(-1.0, 1.0) * rnd.uniform(1.0, 6.0)
    bend = rnd.uniform(0.0, 0.008) * h
    pad = rnd.uniform(0.04, 0.10)
    desk = tuple(int(c) for c in np.clip(np.array([rnd.randint(50, 160)] * 3) + [rnd.randint(-15, 15)
                                                                             for _ in range(3)], 0, 255))
    shade = rnd.uniform(0.08, 0.35)
    shadow = rnd.random() < 0.5
    blur = rnd.uniform(0.3, 1.5)
    noise = rnd.uniform(3.0, 11.0)
    quality = rnd.randint(60, 90)

    a = np.asarray(img, dtype=np.uint8)
    # Bent page: rows shift up/down along a half sine across the width.
    if bend > 0.5:
        xx, yy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        dy = (bend * np.sin(np.pi * xx / w)).astype(np.float32)
        a = cv2.remap(a, xx, yy - dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=paper)
    # Page on the desk, then the camera's perspective and rotation.
    px, py = int(w * pad), int(h * pad)
    cw, ch = w + 2 * px, h + 2 * py
    src = np.float32([[px, py], [px + w, py], [px + w, py + h], [px, py + h]])
    k = tilt * w
    dst = src.copy()
    if side == "top":
        dst[0, 0] += k; dst[1, 0] -= k  # noqa: E702
    elif side == "bottom":
        dst[3, 0] += k; dst[2, 0] -= k  # noqa: E702
    elif side == "left":
        dst[0, 1] += k; dst[3, 1] -= k  # noqa: E702
    else:
        dst[1, 1] += k; dst[2, 1] -= k  # noqa: E702
    dst += np.float32([[rnd.uniform(-1, 1) * 0.01 * w, rnd.uniform(-1, 1) * 0.01 * h] for _ in range(4)])
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    centre = np.float32([cw / 2, ch / 2])
    dst = (dst - centre) @ np.float32([[c, -s], [s, c]]) + centre
    m = cv2.getPerspectiveTransform(src, dst.astype(np.float32))
    canvas = np.full((ch, cw, 3), desk, dtype=np.uint8)
    canvas[py:py + h, px:px + w] = a
    mask = np.zeros((ch, cw), dtype=np.uint8)
    mask[py:py + h, px:px + w] = 255
    page = cv2.warpPerspective(canvas, m, (cw, ch), flags=cv2.INTER_CUBIC, borderValue=desk)
    mask = cv2.warpPerspective(mask, m, (cw, ch), flags=cv2.INTER_LINEAR)
    back = np.full_like(page, desk)
    out = np.where(mask[..., None] > 127, page, back).astype(np.float32)

    # Light: a gradient in a random direction plus a vignette, and sometimes a soft shadow.
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    theta = rnd.uniform(0, 2 * np.pi)
    g = np.cos(theta) * xx / cw + np.sin(theta) * yy / ch
    g = (g - g.min()) / (g.max() - g.min() + 1e-9)
    r2 = ((xx - cw / 2) / cw) ** 2 + ((yy - ch / 2) / ch) ** 2
    light = 1.0 - shade * g - 0.5 * shade * r2 / r2.max()
    if shadow:
        sx, sy = rnd.uniform(0, cw), rnd.uniform(0, ch)
        sr = rnd.uniform(0.2, 0.45) * max(cw, ch)
        light -= rnd.uniform(0.08, 0.2) * np.exp(-(((xx - sx) ** 2 + (yy - sy) ** 2) / (2 * sr ** 2)))
    out *= np.clip(light, 0.3, 1.0)[..., None]
    out = cv2.GaussianBlur(out, (0, 0), blur)
    out += nrng.normal(0.0, noise, size=out.shape).astype(np.float32)
    img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    params = {"kind": "photo", "keystone": round(tilt, 4), "keystone_side": side, "rotation_deg": round(angle, 3),
              "bend_px": round(bend, 2), "desk_margin": round(pad, 4), "shading": round(shade, 4),
              "shadow": shadow, "blur_radius": round(blur, 3), "noise_sigma": round(noise, 3),
              "jpeg_quality": quality}
    return img, params


# ----------------------------------------------------------------------------- report

def generate_report(index: int, seed: int = SEED) -> tuple[Image.Image, dict, int]:
    """Build one report. Returns (image, ground truth dict, jpeg quality)."""
    rseed = seed * 1000 + index
    rnd = random.Random(rseed)
    nrng = np.random.default_rng(rseed)
    rid = f"rpt_{index:03d}"

    sex = rnd.choice(("female", "male"))
    age = rnd.randint(18, 85)
    system = rnd.choice(list(UNIT_SYSTEMS))
    decimal_comma = system == "mass_per_litre" and rnd.random() < 0.5
    range_style = rnd.choice(("ascii", "dash", "tight"))
    layout = rnd.choice(LAYOUTS)
    family = rnd.choice(list(FONTS))
    rows = make_rows(rnd, age, sex, system, decimal_comma, range_style)

    size = rnd.randint(20, 30)
    while size > 14 and not _fits(size, family, layout, rows):
        size -= 1
    paper = (rnd.randint(240, 255), rnd.randint(238, 253), rnd.randint(228, 250))
    gray = rnd.randint(0, 70)
    ink = (gray, gray, gray + rnd.randint(0, 25))

    page = Page(rnd, family, size, paper, ink)
    _draw_header(page, rnd, rid, age, sex)
    _draw_body(page, rnd, layout, rows)
    _draw_footer(page)
    if page.y > PAGE_H - MARGIN:
        raise RuntimeError(f"{rid}: content overflows the page")

    img, deg = degrade(page.img, rnd, nrng, paper)
    truth = {
        "id": rid,
        "seed": rseed,
        "synthetic": True,
        "patient": {"age": age, "sex": sex},
        "layout": layout,
        "font": family,
        "font_size": size,
        "unit_system": system,
        "decimal_comma": decimal_comma,
        "degradation": deg,
        "rows": [r.to_json() for r in rows],
    }
    return img, truth, deg["jpeg_quality"]


def split_ids(n_total: int = N_TOTAL, n_dev: int = N_DEV, seed: int = SEED) -> dict[str, str]:
    """Report id -> "dev" or "test" (fixed by the seed)."""
    order = random.Random(seed).sample(range(n_total), n_total)
    return {f"rpt_{i:03d}": ("dev" if pos < n_dev else "test") for pos, i in enumerate(order)}


# ----------------------------------------------------------------------------- v2 layouts
#
# Added for v2, after the v1 evaluation (git tag eval-freeze) showed that real reports print
# their columns in orders the v1 layouts never produced. These layouts copy the column orders,
# flag words and unit spellings of public sample reports (eval/external/SOURCES.md):
#
#   word_flag          Test | Result | Low/High/Normal | Reference | Unit     (+ method line)
#   star_flag          Test | Result | H*/L* | Bio. ref. range | Unit
#   unit_before_range  Test | Result + H/L | Units | [Ref interval] | Accession | Collected
#   two_line           Test name on its own line; Result, flag word, range, unit below it
#
# They use their own seed, ids (syn2_NNN) and output folder (eval/data_v2/), so the v1 reports
# and their held-out test split are unchanged.

SEED_V2 = 20261207
N_TOTAL_V2 = 150
N_DEV_V2 = 50
DEFAULT_OUT_V2 = HERE / "data_v2"
EXPECTED_MANIFEST_V2 = HERE / "expected_manifest_v2.json"

LAYOUTS_V2 = ("word_flag", "star_flag", "unit_before_range", "two_line")

_US = {k: ("mg/dL",) for k in ("glucose", "total_cholesterol", "ldl", "hdl", "triglycerides",
                               "creatinine", "bun", "urea", "bilirubin")}
UNIT_SYSTEMS_V2: dict[str, dict[str, tuple[str, ...]]] = {
    # US commercial-lab style: K/mcL, x10E3/uL, mcg/dL.
    "us_lab": {
        **_US, "hemoglobin": ("g/dL",), "hematocrit": ("%",), "rbc": ("M/µL", "10^6/µL"),
        "wbc": ("K/µL", "10^3/µL"), "platelets": ("K/µL", "10^3/µL"), "mcv": ("fL",),
        "ferritin": ("ng/mL",), "iron": ("µg/dL",), "hba1c": ("%",), "alt": ("U/L", "IU/L"),
        "ast": ("U/L", "IU/L"), "ggt": ("U/L", "IU/L"), "tsh": ("µIU/mL", "mIU/L"), "ft4": ("ng/dL",),
    },
    # South Asian lab style: gm%, mill/cumm, /cumm, lakhs/cumm.
    "per_cumm": {
        **_US, "hemoglobin": ("g/dL",), "hematocrit": ("%",), "rbc": ("M/mm3",),
        "wbc": ("/mm3", "cells/mm3"), "platelets": ("/mm3", "lakh/mm3"), "mcv": ("fL",),
        "ferritin": ("ng/mL",), "iron": ("µg/dL",), "hba1c": ("%",), "alt": ("U/L", "IU/L"),
        "ast": ("U/L", "IU/L"), "ggt": ("U/L", "IU/L"), "tsh": ("µIU/mL", "mU/L"), "ft4": ("ng/dL",),
    },
    "si": UNIT_SYSTEMS["si"],
}
UNIT_SPELLINGS_V2: dict[str, tuple[str, ...]] = {
    **UNIT_SPELLINGS,
    "g/dL": ("gm%", "gm/dL", "g/dl"), "M/µL": ("M/mcL", "M/uL"),
    "10^6/µL": ("x10E6/uL", "10^6/uL"), "K/µL": ("K/mcL", "K/uL", "Thou/uL"),
    "10^3/µL": ("x10E3/uL", "10^3/uL"), "M/mm3": ("mill/cumm", "Million/cumm", "million/cumm"),
    "/mm3": ("/cumm", "cumm"), "cells/mm3": ("cells/cumm",), "lakh/mm3": ("Lakhs/cumm", "lakh/cumm"),
    "µg/dL": ("mcg/dL", "ug/dL"), "µIU/mL": ("uIU/mL", "µIU/mL"),
}
P_SPELLING_V2 = 0.6

# Real-world spellings of test names (on top of the v1 names).
_EXTRA_NAMES_V2: dict[str, tuple[str, ...]] = {
    "hemoglobin": ("Hemoglobin (Hb)", "Haemoglobin (Hb)"),
    "hematocrit": ("Packed Cell Volume (PCV)", "Hematocrit (HCT)"),
    "rbc": ("Total RBC count", "RBC Count"),
    "wbc": ("Total WBC count", "Total Leucocyte Count", "TLC"),
    "platelets": ("Platelet Count",),
    "mcv": ("Mean Corpuscular Volume (MCV)",),
    "total_cholesterol": ("Cholesterol Total", "Cholesterol, Total"),
    "bilirubin": ("Bilirubin Total", "Bilirubin, Total"),
    "alt": ("ALT (SGPT)",), "ast": ("AST (SGOT)",),
    "tsh": ("TSH, Serum", "TSH 3rd Generation"),
    "hba1c": ("Glycosylated Hemoglobin, HbA1c", "Hemoglobin A1C"),
    "creatinine": ("Creatinine, Serum",),
}
NAMES_V2 = {k: v + _EXTRA_NAMES_V2.get(k, ()) for k, v in V1_SYNONYMS.items()}

METHODS = ("Calculated", "Spectrophotometry", "Electrical Impedance", "Immunoturbidimetry",
           "Enzymatic", "CLIA")


def _flag_word(r: Row, rr, normal_word: bool) -> str:
    if r.status == "ok":
        return "Normal" if normal_word else ""
    if r.status not in ("low", "high"):  # v2.1: rows never compared (sex hormones, unclear CRP)
        return ""
    word = "High" if r.status == "high" else "Low"
    if r.status == "high" and rr.high is not None and r.canonical_value > 2 * rr.high:
        word = "Very High"
    return word


def _columns(p: Page, header: list[str], cells: list[list[str]]) -> list[float]:
    gap = p.size * 1.6
    widths = [max([p.width(h, p.bold)] + [p.width(r[i]) for r in cells]) for i, h in enumerate(header)]
    xs = [MARGIN]
    for w in widths[:-1]:
        xs.append(xs[-1] + w + gap)
    return xs


def _body_v2(layout: str, rows: list[Row], rrs: list, rnd: random.Random):
    """(header, cells, flag texts) for a v2 layout."""
    normal_word = rnd.random() < 0.6
    if layout in ("word_flag", "two_line"):
        flags = [_flag_word(r, rr, normal_word) for r, rr in zip(rows, rrs)]
        header = ["Investigation", "Result", "", "Reference Value", "Unit"]
        cells = [[r.printed_name, r.value_text, f, r.range_text, r.unit_text] for r, f in zip(rows, flags)]
    elif layout == "star_flag":
        flags = [{"high": "H*", "low": "L*"}.get(r.status, "") for r in rows]
        header = ["TEST DESCRIPTION", "RESULT", "FLAG", "BIO. REF. RANGE", "UNIT"]
        cells = [[r.printed_name, r.value_text, f, r.range_text, r.unit_text] for r, f in zip(rows, flags)]
    elif layout == "unit_before_range":
        flags = [{"high": "H", "low": "L"}.get(r.status, "") for r in rows]
        acc = f"{rnd.randrange(10, 30)}-{rnd.randrange(100, 999)}-{rnd.randrange(100000, 999999)}"
        day = f"{rnd.randrange(1, 28):02d}-{rnd.choice(('Jan', 'Mar', 'Jun', 'Sep', 'Nov'))}-26"
        header = ["Procedure", "Result", "Units", "Ref Interval", "Accession", "Collected"]
        cells = [[r.printed_name, f"{r.value_text} {f}".strip(), r.unit_text, r.range_text, acc, day]
                 for r, f in zip(rows, flags)]
    else:
        raise ValueError(layout)
    return header, cells, flags


def _draw_body_v2(p: Page, rnd: random.Random, layout: str, header, cells) -> None:
    methods = layout == "word_flag" and rnd.random() < 0.5
    xs = _columns(p, header, cells)
    if layout == "two_line":  # values start just after the "Investigation" header
        start = MARGIN + p.width(header[0], p.bold) + p.size * 1.6
        xs = [MARGIN] + [x - xs[1] + start for x in xs[1:]]
    for x, h in zip(xs, header):
        p.text(x, h, p.bold)
    p.newline()
    p.rule(1)
    for row in cells:
        if layout == "two_line":
            p.text(MARGIN, row[0], p.bold)
            p.newline(0.95)
            for x, c in zip(xs[1:], row[1:]):
                p.text(x, c)
            p.newline(1.15)
            continue
        for x, c in zip(xs, row):
            p.text(x, c)
        if methods:
            p.newline(0.8)
            p.text(MARGIN, rnd.choice(METHODS), p.small)
        p.newline()


def _fits_v2(p_size: int, family: str, layout: str, header, cells) -> bool:
    font = ImageFont.truetype(str(FONT_DIR / FONTS[family][0]), p_size)
    bold = ImageFont.truetype(str(FONT_DIR / FONTS[family][1]), p_size)
    widths = [max([bold.getlength(h)] + [font.getlength(r[i]) for r in cells]) for i, h in enumerate(header)]
    width = sum(widths) + p_size * 1.6 * (len(widths) - 1) + (p_size * 8 if layout == "two_line" else 0)
    per_row = {"two_line": 2.2, "word_flag": 1.9}.get(layout, 1.0)
    height = (len(cells) * per_row + 18) * p_size * 1.85
    return width < PAGE_W - 2 * MARGIN and height < PAGE_H - 2 * MARGIN


def generate_report_v2(index: int, seed: int = SEED_V2) -> tuple[Image.Image, dict, int]:
    """Build one v2 report. Returns (image, ground truth dict, jpeg quality)."""
    rseed = seed * 1000 + index
    rnd = random.Random(rseed)
    nrng = np.random.default_rng(rseed)
    rid = f"syn2_{index:03d}"

    sex = rnd.choice(("female", "male"))
    age = rnd.randint(18, 85)
    layout = rnd.choice(LAYOUTS_V2)
    system = rnd.choice(list(UNIT_SYSTEMS_V2))
    decimal_comma = system == "si" and rnd.random() < 0.3
    range_style = "bracket" if layout == "unit_before_range" else rnd.choice(("ascii", "dash", "tight"))
    family = rnd.choice(list(FONTS))
    rows = make_rows(rnd, age, sex, system, decimal_comma, range_style,
                     unit_systems=UNIT_SYSTEMS_V2, spellings=UNIT_SPELLINGS_V2,
                     p_spelling=P_SPELLING_V2, names=NAMES_V2, bun_systems=("us_lab", "per_cumm"))
    rrs = [select_range(r.analyte, age, sex) for r in rows]
    header, cells, flags = _body_v2(layout, rows, rrs, rnd)
    for r, f in zip(rows, flags):
        r.flag_text = f

    size = rnd.randint(20, 30)
    while size > 14 and not _fits_v2(size, family, layout, header, cells):
        size -= 1
    paper = (rnd.randint(240, 255), rnd.randint(238, 253), rnd.randint(228, 250))
    gray = rnd.randint(0, 70)
    ink = (gray, gray, gray + rnd.randint(0, 25))

    page = Page(rnd, family, size, paper, ink)
    _draw_header(page, rnd, rid, age, sex)
    _draw_body_v2(page, rnd, layout, header, cells)
    _draw_footer(page)
    if page.y > PAGE_H - MARGIN:
        raise RuntimeError(f"{rid}: content overflows the page")

    img, deg = degrade(page.img, rnd, nrng, paper)
    truth = {
        "id": rid,
        "seed": rseed,
        "synthetic": True,
        "generator": "v2",
        "patient": {"age": age, "sex": sex},
        "layout": layout,
        "font": family,
        "font_size": size,
        "unit_system": system,
        "decimal_comma": decimal_comma,
        "degradation": deg,
        "rows": [r.to_json() for r in rows],
    }
    return img, truth, deg["jpeg_quality"]


def split_ids_v2(n_total: int = N_TOTAL_V2, n_dev: int = N_DEV_V2, seed: int = SEED_V2) -> dict[str, str]:
    order = random.Random(seed).sample(range(n_total), n_total)
    return {f"syn2_{i:03d}": ("dev" if pos < n_dev else "test") for pos, i in enumerate(order)}


# ----------------------------------------------------------------------------- v2.1 analytes
#
# Added for v2.1: reports with the tests added in v2.1 (electrolytes, calcium, magnesium,
# vitamin D, vitamin B12, folate, CRP / hs-CRP, sex hormones), drawn with the v1 and v2 layouts.
# They also contain:
#   * CRP rows of four kinds: standard CRP with a standard range, hs-CRP named as such, a bare
#     "CRP" whose printed range shows it is hs-CRP, and a bare "CRP" with no printed range (which
#     must be marked Check);
#   * sex hormone rows (estradiol, LH, FSH, progesterone, prolactin), which must always be Check;
#   * "distractor" rows for different tests with similar names (ionized calcium, red cell folate,
#     1,25-dihydroxy vitamin D, 17-OH progesterone), which must not be read as a supported test.
# Own seed, ids (syn21_NNN) and output folder (eval/data_v21/): the v1 and v2 reports are unchanged.

SEED_V21 = 20261211
N_TOTAL_V21 = 150
N_DEV_V21 = 50
DEFAULT_OUT_V21 = HERE / "data_v21"
EXPECTED_MANIFEST_V21 = HERE / "expected_manifest_v21.json"

LAYOUTS_V21 = LAYOUTS + LAYOUTS_V2

NEW_PANELS_V21: dict[str, tuple[str, ...]] = {
    "Electrolytes": ("sodium", "potassium", "chloride"),
    "Minerals": ("calcium", "magnesium"),
    "Vitamins": ("vitamin_d", "vitamin_b12", "folate"),
    "Inflammation": ("crp_any",),
    "Sex hormones": ("estradiol", "lh", "fsh", "progesterone", "prolactin"),
}
OLD_PANELS_V21: dict[str, tuple[str, ...]] = {
    "Thyroid": ("tsh", "ft4"),
    "Kidney": ("creatinine", "urea_or_bun"),
    "Glucose": ("glucose", "hba1c"),
}
PANEL_ORDER_V21 = ("Glucose", "Kidney", "Electrolytes", "Minerals", "Vitamins", "Inflammation",
                   "Thyroid", "Sex hormones")

# Printed test names, frozen here so that later synonym changes do not change these reports.
NAMES_V21: dict[str, tuple[str, ...]] = {
    "sodium": ("Sodium", "Sodium (Na)", "Na", "Sodium, Serum", "Serum Sodium", "Na+"),
    "potassium": ("Potassium", "Potassium (K)", "K", "Potassium, Serum", "K+"),
    "chloride": ("Chloride", "Chloride (Cl)", "Cl", "Chloride, Serum"),
    "calcium": ("Calcium", "Calcium, Total", "Total Calcium", "Serum Calcium"),
    "magnesium": ("Magnesium", "Magnesium, Serum", "Serum Magnesium"),
    "vitamin_d": ("Vitamin D (25-OH)", "25-OH Vitamin D", "25-Hydroxy Vitamin D", "Vitamin D, 25-Hydroxy",
                  "25(OH)D", "Vitamin D Total", "25-OH Vitamin D, Total"),
    "vitamin_b12": ("Vitamin B12", "Vit. B12", "B12", "Vitamin B12, Serum", "Cobalamin"),
    "folate": ("Folate", "Folate, Serum", "Serum Folate", "Folic Acid"),
    "crp": ("CRP", "C-Reactive Protein", "C-reactive protein, serum", "CRP, Serum"),
    "hs_crp": ("hs-CRP", "hsCRP", "CRP, High Sensitivity", "High Sensitivity CRP", "hs-C-Reactive Protein"),
    "estradiol": ("Estradiol", "Estradiol (E2)", "Oestradiol", "E2"),
    "lh": ("LH", "Luteinizing Hormone", "Luteinizing Hormone (LH)"),
    "fsh": ("FSH", "Follicle Stimulating Hormone", "Follicle-Stimulating Hormone (FSH)"),
    "progesterone": ("Progesterone", "Progesterone, Serum"),
    "prolactin": ("Prolactin", "PRL", "Prolactin, Serum"),
    **{k: NAMES_V2[k] for k in ("tsh", "ft4", "creatinine", "bun", "urea", "glucose", "hba1c")},
}

UNIT_SYSTEMS_V21: dict[str, dict[str, tuple[str, ...]]] = {
    "conventional": {
        "sodium": ("mEq/L", "mmol/L"), "potassium": ("mEq/L", "mmol/L"), "chloride": ("mEq/L", "mmol/L"),
        "calcium": ("mg/dL",), "magnesium": ("mg/dL", "mEq/L"), "vitamin_d": ("ng/mL",),
        "vitamin_b12": ("pg/mL",), "folate": ("ng/mL",), "crp": ("mg/L", "mg/dL"), "hs_crp": ("mg/L",),
        "estradiol": ("pg/mL",), "lh": ("mIU/mL",), "fsh": ("mIU/mL",), "progesterone": ("ng/mL",),
        "prolactin": ("ng/mL",), "tsh": ("µIU/mL", "mIU/L"), "ft4": ("ng/dL",), "creatinine": ("mg/dL",),
        "bun": ("mg/dL",), "urea": ("mg/dL",), "glucose": ("mg/dL",), "hba1c": ("%",),
    },
    "si": {
        "sodium": ("mmol/L",), "potassium": ("mmol/L",), "chloride": ("mmol/L",), "calcium": ("mmol/L",),
        "magnesium": ("mmol/L",), "vitamin_d": ("nmol/L",), "vitamin_b12": ("pmol/L",),
        "folate": ("nmol/L",), "crp": ("mg/L",), "hs_crp": ("mg/L",), "estradiol": ("pmol/L",),
        "lh": ("IU/L",), "fsh": ("IU/L",), "progesterone": ("nmol/L",), "prolactin": ("µg/L", "ng/mL"),
        "tsh": ("mIU/L",), "ft4": ("pmol/L",), "creatinine": ("µmol/L",), "bun": ("mmol/L",),
        "urea": ("mmol/L",), "glucose": ("mmol/L",), "hba1c": ("mmol/mol", "%"),
    },
}
UNIT_SPELLINGS_V21: dict[str, tuple[str, ...]] = {
    **UNIT_SPELLINGS_V2,
    "mEq/L": ("meq/L", "mEq/l"), "ng/mL": ("ng/ml",), "pg/mL": ("pg/ml",), "mg/L": ("mg/l",),
    "mIU/mL": ("mIU/ml",), "nmol/L": ("nmol/l",), "pmol/L": ("pmol/l",), "IU/L": ("IU/l",),
}

# Sampling bounds (canonical units) for the v2.1 tests; the others come from PLAUSIBLE.
PLAUSIBLE_V21: dict[str, tuple[float, float]] = {
    **PLAUSIBLE,
    "sodium": (124.0, 154.0), "potassium": (2.8, 6.4), "chloride": (88.0, 116.0),
    "calcium": (7.0, 12.2), "magnesium": (1.0, 3.4), "vitamin_d": (6.0, 95.0),
    "vitamin_b12": (90.0, 1600.0), "folate": (1.0, 22.0), "crp": (0.2, 120.0), "hs_crp": (0.1, 12.0),
    "estradiol": (8.0, 350.0), "lh": (0.8, 45.0), "fsh": (0.8, 60.0), "progesterone": (0.05, 22.0),
    "prolactin": (2.0, 45.0),
}
HIGH_ONLY_V21 = HIGH_ONLY | {"crp", "hs_crp"}

# Ranges printed next to sex hormone results (ABIM, January 2026; text only, never compared):
# female follicular phase and adult male, in canonical units. None: no ABIM range for men.
HORMONE_PRINTED: dict[str, dict[str, tuple[float | None, float | None] | None]] = {
    "estradiol": {"female": (10, 180), "male": None},
    "lh": {"female": (1, 12), "male": (2, 9)},
    "fsh": {"female": (2, 9), "male": (1, 7)},
    "progesterone": {"female": (0.02, 0.9), "male": (0.12, 0.3)},
    "prolactin": {"female": (None, 20), "male": (None, 20)},
}

# Different tests with names close to a supported one (ABIM ranges, printed only).
DISTRACTORS: tuple[tuple[str, str, float, str, str], ...] = (
    ("Calcium, Ionized", "1.21", 1.21, "mmol/L", "1.16 - 1.31"),
    ("Ionized Calcium", "1.24", 1.24, "mmol/L", "1.16 - 1.31"),
    ("RBC Folate", "320", 320.0, "ng/mL", "150 - 450"),
    ("1,25-Dihydroxy Vitamin D", "42", 42.0, "pg/mL", "15 - 60"),
    ("17-OH Progesterone", "85", 85.0, "ng/dL", "< 285"),
)
P_DISTRACTOR = 0.35
# Tilted phone photos of the page (photo_degrade) and slanted (italic) H/L flags, added in v2.1
# after a manual test of the live app on a tilted photo (README "Known limitations").
P_PHOTO_V21 = 0.4
P_ITALIC_FLAGS_V21 = 0.4


def _decimals_v21(key: str, unit: str, v: float) -> int:
    if key in ("sodium", "chloride", "vitamin_b12", "estradiol"):
        return 0
    if key == "vitamin_d":
        return 0 if unit == "nmol/L" else 1
    if key in ("calcium", "magnesium"):
        return 2 if unit == "mmol/L" else 1
    if key in ("potassium", "folate", "lh", "fsh", "prolactin"):
        return 1
    if key == "crp":
        return 2 if unit == "mg/dL" else 1
    if key in ("hs_crp", "progesterone"):
        return 2 if v < 10 else 1
    return _decimals(key, unit, v)


def _sample_log(rnd: random.Random, lo: float, hi: float) -> float:
    return math.exp(rnd.uniform(math.log(lo), math.log(hi)))


def _hormone_range_text(key: str, sex: str, unit: str, dp: int, decimal_comma: bool,
                        rnd: random.Random) -> str:
    lim = HORMONE_PRINTED[key][sex]
    if lim is None:
        return ""
    f = lambda x: _format_number(units.from_canonical(key, x, unit), dp, decimal_comma)  # noqa: E731
    lo, hi = lim
    text = f"< {f(hi)}" if lo is None else f"{f(lo)} - {f(hi)}"
    if sex == "female" and lo is not None and rnd.random() < 0.4:
        text = f"Follicular {text}"
    return text


def _crp_row_kind(rnd: random.Random) -> str:
    u = rnd.random()
    if u < 0.35:
        return "standard"
    if u < 0.65:
        return "hs_named"
    if u < 0.82:
        return "bare_hs_range"
    return "bare_no_range"


def make_rows_v21(rnd: random.Random, age: int, sex: str, system: str, decimal_comma: bool,
                  range_style: str) -> list[Row]:
    new = rnd.sample(list(NEW_PANELS_V21), rnd.choice((2, 2, 3, 3, 4)))
    if rnd.random() < 0.45 and "Sex hormones" not in new:
        new.append("Sex hormones")
    old = [rnd.choice(list(OLD_PANELS_V21))] if rnd.random() < 0.5 else []
    panels = sorted(new + old, key=PANEL_ORDER_V21.index)
    unit_systems = UNIT_SYSTEMS_V21
    rows: list[Row] = []
    for panel in panels:
        keys = list(NEW_PANELS_V21.get(panel) or OLD_PANELS_V21[panel])
        if panel == "Sex hormones":
            pool = keys if sex == "female" else ["lh", "fsh", "prolactin", "estradiol"]
            chosen = set(rnd.sample(pool, rnd.randint(2, len(pool))))
            keys = [k for k in pool if k in chosen]
        for key in keys:
            kind = None
            if key == "urea_or_bun":
                key = "bun" if system == "conventional" else "urea"
            elif key == "crp_any":
                kind = _crp_row_kind(rnd)
                key = "hs_crp" if kind in ("hs_named", "bare_hs_range") else "crp"
            name_key = "crp" if kind in ("bare_hs_range", "bare_no_range") else key
            if rnd.random() < P_UNIT_MIX:
                other = rnd.choice([s for s in unit_systems if s != system])
                unit = rnd.choice(unit_systems[other][key])
            else:
                opts = unit_systems[system][key]
                unit = opts[0] if rnd.random() < 0.7 else rnd.choice(opts)
            hormone = key in HORMONE_PRINTED
            rr = None if hormone else select_range(key, age, sex)
            if hormone:
                canon_true = _sample_log(rnd, *PLAUSIBLE_V21[key])
            else:
                assert rr is not None, key
                canon_true = _sample_canonical_v21(rnd, key, rr, rnd.random() < P_ABNORMAL)
            disp = units.from_canonical(key, canon_true, unit)
            dp = _decimals_v21(key, unit, disp)
            value = round(disp, dp)
            canonical = units.to_canonical(key, value, unit)
            if hormone or kind == "bare_no_range":
                status = "check"
            else:
                status = classify(canonical, rr)
            unit_text = unit
            if unit in UNIT_SPELLINGS_V21 and rnd.random() < P_SPELLING_V2:
                unit_text = rnd.choice(UNIT_SPELLINGS_V21[unit])
            assert units.resolve_unit(key, unit_text) == units.resolve_unit(key, unit)
            if hormone:
                range_text = _hormone_range_text(key, sex, unit, dp, decimal_comma, rnd)
            elif kind == "bare_no_range":
                range_text = ""
            elif key in ("crp", "hs_crp"):
                # Printed from 0 so that the parsed range has an explicit upper limit.
                hi = range_in_unit(rr, unit)[1]
                f = lambda x: _format_number(x, max(dp, 1), decimal_comma)  # noqa: E731
                range_text = (f"[{f(0)}-{f(hi)}]" if range_style == "bracket" else f"{f(0)} - {f(hi)}")
            else:
                r_dp = dp if dp > 0 else _decimals_v21(key, unit, min(
                    x for x in range_in_unit(rr, unit) if x is not None))
                range_text = _range_text(rr, unit, r_dp, range_style, decimal_comma)
            rows.append(Row(
                analyte=key,
                printed_name=rnd.choice(NAMES_V21[name_key]),
                value_text=_format_number(value, dp, decimal_comma),
                value=value,
                unit_text=unit_text,
                unit=unit,
                canonical_value=canonical,
                canonical_unit=units.canonical_unit(key),
                range_text=range_text,
                flag={"low": "L", "high": "H"}.get(status, ""),
                status=status,
                category=panel,
            ))
    if rows and rnd.random() < P_DISTRACTOR:
        name, vtext, v, unit, rtext = rnd.choice(DISTRACTORS)
        if decimal_comma:
            vtext, rtext = vtext.replace(".", ","), rtext.replace(".", ",")
        rows.insert(rnd.randrange(len(rows) + 1), Row(
            analyte=DISTRACTOR, printed_name=name, value_text=vtext, value=v, unit_text=unit, unit=unit,
            canonical_value=v, canonical_unit=unit, range_text=rtext, flag="", status="ok",
            category=rows[0].category))
    return rows


DISTRACTOR = "distractor"


def _sample_canonical_v21(rnd: random.Random, key: str, rr, abnormal: bool) -> float:
    pmin, pmax = PLAUSIBLE_V21[key]
    lo = rr.low if rr.low is not None else pmin
    hi = rr.high if rr.high is not None else pmax
    if abnormal:
        dirs = []
        if rr.low is not None and rr.low > pmin and key not in HIGH_ONLY_V21:
            dirs.append("low")
        if rr.high is not None and rr.high < pmax:
            dirs.append("high")
        if dirs:
            u = 0.02 + 0.98 * rnd.random() ** 1.7
            if rnd.choice(dirs) == "low":
                return rr.low - (rr.low - pmin) * u
            return rr.high + (pmax - rr.high) * u
    width = hi - lo
    return rnd.triangular(lo + 0.03 * width, hi - 0.03 * width)


def generate_report_v21(index: int, seed: int = SEED_V21) -> tuple[Image.Image, dict, int]:
    """Build one v2.1 report. Returns (image, ground truth dict, jpeg quality)."""
    rseed = seed * 1000 + index
    rnd = random.Random(rseed)
    nrng = np.random.default_rng(rseed)
    rid = f"syn21_{index:03d}"

    sex = rnd.choice(("female", "male"))
    age = rnd.randint(18, 85)
    layout = rnd.choice(LAYOUTS_V21)
    system = rnd.choice(list(UNIT_SYSTEMS_V21))
    decimal_comma = system == "si" and rnd.random() < 0.3
    range_style = "bracket" if layout == "unit_before_range" else rnd.choice(("ascii", "dash", "tight"))
    family = rnd.choice(list(FONTS))
    rows = make_rows_v21(rnd, age, sex, system, decimal_comma, range_style)
    v2_layout = layout in LAYOUTS_V2
    if v2_layout:
        rrs = [select_range(r.analyte, age, sex) if r.status in ("low", "high") else None for r in rows]
        header, cells, flags = _body_v2(layout, rows, rrs, rnd)
        for r, f in zip(rows, flags):
            r.flag_text = f

    size = rnd.randint(20, 30)
    fits = ((lambda sz: _fits_v2(sz, family, layout, header, cells)) if v2_layout
            else (lambda sz: _fits(sz, family, layout, rows)))
    while size > 14 and not fits(size):
        size -= 1
    paper = (rnd.randint(240, 255), rnd.randint(238, 253), rnd.randint(228, 250))
    gray = rnd.randint(0, 70)
    ink = (gray, gray, gray + rnd.randint(0, 25))

    page = Page(rnd, family, size, paper, ink)
    italic_flags = rnd.random() < P_ITALIC_FLAGS_V21
    if italic_flags:
        page.flag_shear = rnd.uniform(0.18, 0.32)
    photo = rnd.random() < P_PHOTO_V21
    _draw_header(page, rnd, rid, age, sex)
    if v2_layout:
        _draw_body_v2(page, rnd, layout, header, cells)
    else:
        _draw_body(page, rnd, layout, rows)
    _draw_footer(page)
    if page.y > PAGE_H - MARGIN:
        raise RuntimeError(f"{rid}: content overflows the page")

    img, deg = (photo_degrade if photo else degrade)(page.img, rnd, nrng, paper)
    truth = {
        "id": rid,
        "seed": rseed,
        "synthetic": True,
        "generator": "v2.1",
        "photo": photo,
        "italic_flags": italic_flags,
        "patient": {"age": age, "sex": sex},
        "layout": layout,
        "font": family,
        "font_size": size,
        "unit_system": system,
        "decimal_comma": decimal_comma,
        "degradation": deg,
        "rows": [r.to_json() for r in rows if r.analyte != DISTRACTOR],
        "distractor_rows": [r.printed_name for r in rows if r.analyte == DISTRACTOR],
    }
    return img, truth, deg["jpeg_quality"]


def split_ids_v21(n_total: int = N_TOTAL_V21, n_dev: int = N_DEV_V21, seed: int = SEED_V21) -> dict[str, str]:
    order = random.Random(seed).sample(range(n_total), n_total)
    return {f"syn21_{i:03d}": ("dev" if pos < n_dev else "test") for pos, i in enumerate(order)}


GENERATORS = {
    "v1": (generate_report, split_ids, SEED, N_TOTAL, N_DEV, DEFAULT_OUT, EXPECTED_MANIFEST),
    "v2": (generate_report_v2, split_ids_v2, SEED_V2, N_TOTAL_V2, N_DEV_V2, DEFAULT_OUT_V2, EXPECTED_MANIFEST_V2),
    "v21": (generate_report_v21, split_ids_v21, SEED_V21, N_TOTAL_V21, N_DEV_V21, DEFAULT_OUT_V21,
            EXPECTED_MANIFEST_V21),
}


def encode_jpeg(img: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=False, progressive=False)
    return buf.getvalue()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=list(GENERATORS), default="v1",
                    help="v1 layouts (eval/data/), v2 layouts (eval/data_v2/) or v2.1 tests (eval/data_v21/)")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--n-dev", type=int, default=None)
    ap.add_argument("--check", action="store_true", help="verify hashes against the expected manifest")
    args = ap.parse_args(argv)
    gen_report, gen_splits, seed, n_total, n_dev, out, expected_manifest = GENERATORS[args.set]
    args.seed = seed if args.seed is None else args.seed
    args.n = n_total if args.n is None else args.n
    args.n_dev = n_dev if args.n_dev is None else args.n_dev
    args.out = out if args.out is None else args.out

    splits = gen_splits(args.n, args.n_dev, args.seed)
    manifest: dict = {"seed": args.seed, "n_dev": args.n_dev, "n_test": args.n - args.n_dev, "files": {}}
    for i in range(args.n):
        img, truth, quality = gen_report(i, args.seed)
        split = splits[truth["id"]]
        truth["split"] = split
        d = args.out / split
        d.mkdir(parents=True, exist_ok=True)
        jpg = encode_jpeg(img, quality)
        js = (json.dumps(truth, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        for name, data in ((f"{truth['id']}.jpg", jpg), (f"{truth['id']}.json", js)):
            (d / name).write_bytes(data)
            manifest["files"][f"{split}/{name}"] = hashlib.sha256(data).hexdigest()
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.n} reports ({args.n_dev} dev / {args.n - args.n_dev} test) to {args.out}")

    if args.check:
        expected = json.loads(expected_manifest.read_text(encoding="utf-8"))
        bad = [k for k, v in expected["files"].items() if manifest["files"].get(k) != v]
        if bad or expected["files"].keys() != manifest["files"].keys():
            print(f"MISMATCH: {len(bad)} files differ from {expected_manifest.name}", file=sys.stderr)
            return 1
        print(f"All {len(expected['files'])} files match {expected_manifest.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
