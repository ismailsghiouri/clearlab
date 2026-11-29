"""Questions to bring to the doctor, built from the results.

Related out-of-range results are grouped into one natural question (for example low
hemoglobin, hematocrit and ferritin together), so the list stays short (about 3 to 5
questions) without dropping any result. The questions are neutral: they never suggest a
diagnosis or a treatment. Pure UI text; the analysis pipeline is not involved.
"""

from __future__ import annotations

from clearlab.analytes import ANALYTES
from clearlab.explain import CHECK, HIGH, LOW

MAX_QUESTIONS = 5
MIN_QUESTIONS = 3

# How each test is named inside a sentence ("My hemoglobin and ferritin are low").
SHORT_NAMES: dict[str, str] = {
    "hemoglobin": "hemoglobin", "hematocrit": "hematocrit", "rbc": "red blood cell count",
    "wbc": "white blood cell count", "platelets": "platelet count", "mcv": "MCV",
    "ferritin": "ferritin", "iron": "iron",
    "glucose": "fasting glucose", "hba1c": "HbA1c",
    "total_cholesterol": "total cholesterol", "ldl": "LDL cholesterol", "hdl": "HDL cholesterol",
    "triglycerides": "triglycerides",
    "creatinine": "creatinine", "bun": "BUN", "urea": "urea",
    "alt": "ALT", "ast": "AST", "ggt": "GGT", "bilirubin": "bilirubin",
    "tsh": "TSH", "ft4": "free T4",
    "sodium": "sodium", "potassium": "potassium", "chloride": "chloride",
    "calcium": "calcium", "magnesium": "magnesium",
    "vitamin_d": "vitamin D", "vitamin_b12": "vitamin B12", "folate": "folate",
    "crp": "CRP", "hs_crp": "hs-CRP",
    "estradiol": "estradiol", "lh": "LH", "fsh": "FSH", "progesterone": "progesterone",
    "prolactin": "prolactin",
}

# Groups of related tests, in display order, with the follow-up asked for (one test, several).
GROUPS: list[tuple[tuple[str, ...], str, str]] = [
    (("hemoglobin", "hematocrit", "rbc", "mcv", "ferritin", "iron"),
     "What could explain it, and do I need follow-up tests?",
     "Could these be related, and do I need follow-up tests?"),
    (("glucose", "hba1c"),
     "Should I repeat it or do anything differently?",
     "Should I repeat them or do anything differently?"),
    (("total_cholesterol", "ldl", "hdl", "triglycerides"),
     "What do you recommend checking next?",
     "What do you recommend checking next?"),
    (("creatinine", "bun", "urea"),
     "What could explain it, and should my kidney tests be rechecked?",
     "Could these be related, and should my kidney tests be rechecked?"),
    (("alt", "ast", "ggt", "bilirubin"),
     "What could explain it, and should my liver tests be rechecked?",
     "Could these be related, and should my liver tests be rechecked?"),
    (("tsh", "ft4"),
     "What could explain it, and do I need follow-up thyroid tests?",
     "Could these be related, and do I need follow-up thyroid tests?"),
    (("wbc", "platelets"),
     "What could explain it, and does it need a follow-up test?",
     "Could these be related, and do they need a follow-up test?"),
    (("sodium", "potassium", "chloride", "calcium", "magnesium"),
     "What could explain it, and should it be rechecked?",
     "Could these be related, and should they be rechecked?"),
    (("vitamin_d", "vitamin_b12", "folate"),
     "What could explain it, and should it be rechecked?",
     "Could these be related, and should they be rechecked?"),
    (("crp", "hs_crp"),
     "What could explain it, and should it be repeated?",
     "What could explain them, and should they be repeated?"),
]
GENERIC_FOLLOW_UP = ("What could explain it, and does it need a follow-up test?",
                     "Could these be related, and do they need follow-up tests?")

FILLERS = [
    "Is there anything in these results you would like to follow up on?",
    "Should any of these results be compared with my earlier tests?",
    "When would you suggest repeating these tests?",
]

_KEY_BY_NAME = {a.name.lower(): a.key for a in ANALYTES.values()}


def _key(r: dict) -> str:
    return r.get("analyte") or _KEY_BY_NAME.get(str(r.get("name", "")).lower(), str(r.get("name", "")))


def _short(key: str, r: dict) -> str:
    return SHORT_NAMES.get(key) or str(r.get("name") or key)


def join_names(names: list[str]) -> str:
    """'a', 'a and b', 'a, b and c'; '... cholesterol' items share the word ('total and LDL cholesterol')."""
    names = list(dict.fromkeys(names))
    chol = [n[: -len(" cholesterol")] for n in names if n.endswith(" cholesterol")]
    if len(chol) > 1:
        first = next(i for i, n in enumerate(names) if n.endswith(" cholesterol"))
        rest = [n for n in names if not n.endswith(" cholesterol")]
        rest.insert(first, _join(chol) + " cholesterol")
        names = rest
    return _join(names)


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


PLURAL_NAMES = {"triglycerides"}


def _be(names: list[str]) -> str:
    names = list(dict.fromkeys(names))
    return "is" if len(names) == 1 and names[0] not in PLURAL_NAMES else "are"


def _statement(lows: list[str], highs: list[str]) -> str:
    """'My hemoglobin and ferritin are low' / 'My HDL cholesterol is low and my triglycerides are high'."""
    parts = []
    if lows:
        parts.append(f"{join_names(lows)} {_be(lows)} low")
    if highs:
        parts.append(f"{join_names(highs)} {_be(highs)} high")
    return "My " + " and my ".join(parts) + "."


def questions_for(results: list[dict]) -> list[str]:
    """Neutral questions to bring to the doctor, built from the results (no diagnosis)."""
    groups: dict[int, tuple[list[str], list[str]]] = {}
    unread, hormones, crp_unclear = [], [], False
    for r in results:
        key = _key(r)
        name = _short(key, r)
        context = r.get("context_check")
        if context == "hormone":
            hormones.append(name)
        elif context == "crp_unclear":
            crp_unclear = True
        elif r.get("status") == CHECK:
            unread.append(name)
        if r.get("status") in (LOW, HIGH):
            gi = next((i for i, (keys, _, _) in enumerate(GROUPS) if key in keys), len(GROUPS))
            lows, highs = groups.setdefault(gi, ([], []))
            (lows if r["status"] == LOW else highs).append(name)

    others = []
    if hormones:
        n = len(dict.fromkeys(hormones))
        others.append(f"Which reference range applies to my {join_names(hormones)} "
                      f"{'result' if n == 1 else 'results'}, given my cycle, pregnancy or menopause status?")
    if crp_unclear:
        others.append("Was my CRP test a standard CRP or a high-sensitivity CRP, and which range applies?")
    if unread:
        names = list(dict.fromkeys(unread))
        if len(names) <= 3:
            others.append(f"Can we go over my {join_names(names)} {'value' if len(names) == 1 else 'values'}, "
                          f"which ClearLab could not read clearly?")
        else:
            others.append(f"Can we go over the {len(names)} values ClearLab could not read clearly?")

    abnormal = []
    for gi in sorted(groups):
        lows, highs = groups[gi]
        n = len(dict.fromkeys(lows)) + len(dict.fromkeys(highs))
        single, multi = GROUPS[gi][1:] if gi < len(GROUPS) else GENERIC_FOLLOW_UP
        abnormal.append((lows + highs, f"{_statement(lows, highs)} {single if n == 1 else multi}"))

    # Stay within MAX_QUESTIONS without dropping a result: the last groups share one question.
    slots = max(MAX_QUESTIONS - len(others), 2)
    if len(abnormal) > slots:
        kept, folded = abnormal[: slots - 1], abnormal[slots - 1:]
        names = [n for group_names, _ in folded for n in group_names]
        rest = (f"My {join_names(names)} {_be(names)} also outside the reference range. "
                f"Which of these should we follow up on first?")
        abnormal = kept + [(names, rest)]

    qs = [q for _, q in abnormal] + others
    for filler in FILLERS:
        if len(qs) >= MIN_QUESTIONS:
            break
        qs.append(filler)
    return qs


__all__ = ["questions_for", "join_names"]
