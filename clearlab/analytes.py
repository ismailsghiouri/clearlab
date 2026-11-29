"""Dictionary of supported blood tests (analytes).

Each analyte has a stable key, a display name, a panel/category, a canonical
unit (every value is converted to it before comparison), and the names and
abbreviations it may appear under on a printed report.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Analyte:
    key: str
    name: str
    category: str
    canonical_unit: str
    synonyms: tuple[str, ...]


ANALYTES: dict[str, Analyte] = {
    a.key: a
    for a in [
        # --- Complete blood count ---
        Analyte("hemoglobin", "Hemoglobin", "CBC", "g/dL",
                ("Hemoglobin", "Haemoglobin", "Hb", "Hgb", "HGB")),
        Analyte("hematocrit", "Hematocrit", "CBC", "%",
                ("Hematocrit", "Haematocrit", "Hct", "HCT", "PCV", "Packed cell volume")),
        Analyte("rbc", "Red blood cells", "CBC", "10^12/L",
                ("Red blood cells", "Red blood cell count", "RBC", "RBC count", "Erythrocytes",
                 "Erythrocyte count", "Red cell count", "Total RBC count", "RBC total count")),
        Analyte("wbc", "White blood cells", "CBC", "10^9/L",
                ("White blood cells", "White blood cell count", "WBC", "WBC count", "Leukocytes",
                 "Leucocytes", "Leukocyte count", "Leucocyte count", "White cell count",
                 "Total leukocyte count", "Total leucocyte count", "TLC", "Total WBC count",
                 "WBC total count")),
        Analyte("platelets", "Platelets", "CBC", "10^9/L",
                ("Platelets", "Platelet count", "PLT", "Thrombocytes", "Thrombocyte count")),
        Analyte("mcv", "Mean corpuscular volume", "CBC", "fL",
                ("MCV", "Mean corpuscular volume", "Mean cell volume")),
        # --- Iron ---
        Analyte("ferritin", "Ferritin", "Iron", "ng/mL",
                ("Ferritin", "Serum ferritin", "Ferritin, serum")),
        Analyte("iron", "Serum iron", "Iron", "µg/dL",
                ("Serum iron", "Iron", "Iron, serum", "Fe")),
        # --- Glucose ---
        Analyte("glucose", "Fasting glucose", "Glucose", "mg/dL",
                ("Fasting glucose", "Glucose", "Glucose, fasting", "Fasting blood glucose",
                 "Fasting plasma glucose", "FBG", "FPG", "Blood glucose", "Glycemia")),
        Analyte("hba1c", "HbA1c", "Glucose", "%",
                ("HbA1c", "Hemoglobin A1c", "Haemoglobin A1c", "A1C", "Glycated hemoglobin",
                 "Glycated haemoglobin", "Glycosylated hemoglobin")),
        # --- Lipids ---
        Analyte("total_cholesterol", "Total cholesterol", "Lipids", "mg/dL",
                ("Total cholesterol", "Cholesterol", "Cholesterol, total", "CHOL", "TC")),
        Analyte("ldl", "LDL cholesterol", "Lipids", "mg/dL",
                ("LDL cholesterol", "LDL", "LDL-C", "LDL-cholesterol", "Cholesterol, LDL",
                 "Low-density lipoprotein")),
        Analyte("hdl", "HDL cholesterol", "Lipids", "mg/dL",
                ("HDL cholesterol", "HDL", "HDL-C", "HDL-cholesterol", "Cholesterol, HDL",
                 "High-density lipoprotein")),
        Analyte("triglycerides", "Triglycerides", "Lipids", "mg/dL",
                ("Triglycerides", "Triglyceride", "TG", "TRIG")),
        # --- Kidney ---
        Analyte("creatinine", "Creatinine", "Kidney", "mg/dL",
                ("Creatinine", "Serum creatinine", "Creatinine, serum", "CREA", "Creat")),
        Analyte("bun", "Blood urea nitrogen", "Kidney", "mg/dL",
                ("Blood urea nitrogen", "BUN", "Urea nitrogen", "Urea nitrogen, blood")),
        Analyte("urea", "Urea", "Kidney", "mmol/L",
                ("Urea", "Serum urea", "Blood urea", "Urea, serum")),
        # --- Liver ---
        Analyte("alt", "ALT", "Liver", "U/L",
                ("ALT", "ALAT", "SGPT", "GPT", "Alanine aminotransferase", "Alanine transaminase")),
        Analyte("ast", "AST", "Liver", "U/L",
                ("AST", "ASAT", "SGOT", "GOT", "Aspartate aminotransferase",
                 "Aspartate transaminase")),
        Analyte("ggt", "GGT", "Liver", "U/L",
                ("GGT", "Gamma-GT", "GGTP", "Gamma-glutamyl transferase",
                 "Gamma-glutamyltransferase", "Gamma-glutamyl transpeptidase")),
        Analyte("bilirubin", "Total bilirubin", "Liver", "mg/dL",
                ("Total bilirubin", "Bilirubin", "Bilirubin, total", "T. Bilirubin", "TBIL")),
        # --- Thyroid ---
        Analyte("tsh", "TSH", "Thyroid", "mIU/L",
                ("TSH", "Thyroid stimulating hormone", "Thyroid-stimulating hormone",
                 "Thyrotropin")),
        Analyte("ft4", "Free T4", "Thyroid", "ng/dL",
                ("Free T4", "FT4", "Free thyroxine", "T4, free", "Thyroxine, free")),
    ]
}


def normalize_name(text: str) -> str:
    """Lowercase, fold accents/compatibility forms, and reduce punctuation to single spaces."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"[^\w]+", " ", text)
    return " ".join(text.split())


def _build_index() -> dict[str, str]:
    index: dict[str, str] = {}
    for a in ANALYTES.values():
        for name in (a.name, *a.synonyms):
            norm = normalize_name(name)
            if index.get(norm, a.key) != a.key:
                raise ValueError(f"Synonym {name!r} is ambiguous: {index[norm]} vs {a.key}")
            index[norm] = a.key
    return index


_INDEX = _build_index()


def lookup(name: str) -> Analyte | None:
    """Return the analyte whose name or synonym exactly matches ``name`` (after normalization)."""
    key = _INDEX.get(normalize_name(name))
    return ANALYTES[key] if key else None


def get(key: str) -> Analyte:
    """Return the analyte for a key, raising KeyError if unknown."""
    return ANALYTES[key]


def all_names() -> dict[str, str]:
    """Normalized name -> analyte key, for every known name and synonym."""
    return dict(_INDEX)
