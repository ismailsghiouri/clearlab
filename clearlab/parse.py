"""Turn OCR words into result rows: test name, value, unit, flag and the lab's printed range.

The parser never fixes a reading silently. When it has to repair something (an "O" read
in place of a "0", a unit that only approximately matches), the row records the issue so
the pipeline can mark it "Check".
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from rapidfuzz import fuzz, process

from clearlab import units
from clearlab.analytes import all_names, normalize_name
from clearlab.ocr import Char, Word

# Name matching: fuzzy ratio (0-100) on normalized names.
NAME_MIN_SCORE = 84.0
SHORT_NAME_LEN = 4  # normalized names this short must match exactly (ALT vs AST, TG vs TC)

# Printed flag words, wherever they sit on the line. "N" = the lab explicitly printed "Normal".
FLAGS = {"H": "H", "HH": "H", "HI": "H", "HIGH": "H", "L": "L", "LL": "L", "LO": "L", "LOW": "L",
         "*H": "H", "H*": "H", "*L": "L", "L*": "L", "↑": "H", "↓": "L",
         "NORMAL": "N", "WNL": "N"}
# Words that only qualify a flag ("Very High", "Borderline"): never a unit, never a flag alone.
FLAG_QUALIFIERS = {"VERY", "BORDERLINE", "CRITICAL", "CRIT", "ABNORMAL", "ABN", "SLIGHTLY", "MILDLY"}
_FLAG_WORDS = ["NORMAL", "HIGH", "LOW", "BORDERLINE", "ABNORMAL"]

# Name words that make a different test than the closest supported name: never fuzzy-match
# "Non-HDL cholesterol" to HDL, "Bilirubin direct" to total bilirubin, MCH to MCV.
_EXCLUDED_NAME_WORDS = {"non", "ratio", "direct", "indirect", "absolute", "abs", "vldl", "conjugated",
                        "unconjugated", "index", "distribution", "width", "percent", "mch", "mchc"}
_EXCLUDED_NAME_PHRASES = ("corpuscular hemoglobin", "corpuscular haemoglobin", "cell hemoglobin")
# A name that matches a supported test only after dropping a qualifier, but is a different test
# with a different range (v2.1): never read "Calcium, ionized" as total calcium, "RBC folate" as
# serum folate, "1,25-dihydroxy vitamin D" as 25-OH vitamin D or "17-OH progesterone" as
# progesterone. Checked on the whole printed name, whichever way it matched.
_BLOCKED_WORDS: dict[str, frozenset[str]] = {
    "calcium": frozenset({"ionized", "ionised", "ionic", "ica", "free", "urine", "urinary"}),
    "folate": frozenset({"red", "rbc", "erythrocyte", "cell", "cells"}),
    "vitamin_d": frozenset({"dihydroxy", "dihydroxyvitamin", "calcitriol"}),
    "progesterone": frozenset({"17", "hydroxy", "hydroxyprogesterone", "oh"}),
    "vitamin_b12": frozenset({"active", "holotranscobalamin", "holotc"}),
}
_BLOCKED_ANY = frozenset({"urine", "urinary", "csf"})  # not a blood test
_BLOCKED_NEW = frozenset({"sodium", "potassium", "chloride", "calcium", "magnesium", "crp", "hs_crp", "estradiol",
                          "lh", "fsh", "progesterone", "prolactin", "vitamin_d", "vitamin_b12", "folate"})
# Printed wording that makes a CRP a high-sensitivity CRP.
_HS_CRP = re.compile(r"\b(?:hs|hscrp|high sensitivity|highly sensitive|high sensitive|ultrasensitive|"
                     r"ultra sensitive|cardio|cardiac)\b")
# Qualifiers that do not change which test it is: "TSH, serum", "TSH 3rd generation".
_NAME_QUALIFIERS = re.compile(
    r"\b(?:serum|plasma|s|3rd generation|third generation|ultrasensitive|ultra sensitive|"
    r"calculated|calc)\b")

# Characters OCR often puts in place of digits.
DIGIT_LOOKALIKES = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "l": "1", "I": "1", "|": "1",
                                  "i": "1", "S": "5", "s": "5", "B": "8", "&": "8", "Z": "2", "z": "2",
                                  "g": "9", "G": "6"})
_LOOKALIKE_CHARS = "OoDQlI|iSsB&ZzgG"
_NUMERIC_CHARS = set("0123456789.," + _LOOKALIKE_CHARS)

_DASHES = str.maketrans({"–": "-", "—": "-", "‒": "-", "−": "-", "~": "-", "_": "-", "=": "-"})
_EDGE_PUNCT = "()[]{}|:;'\"`,"

_NAMES = all_names()
_NAME_KEYS = list(_NAMES)


@dataclass
class Token:
    text: str
    conf: float
    chars: tuple[Char, ...] = ()  # per-character confidences, aligned with text (or empty)

    def sub(self, start: int, end: int | None = None) -> "Token":
        """The token's text[start:end], keeping the matching per-character confidences."""
        return Token(self.text[start:end], self.conf, self.chars[start:end] if self.chars else ())


@dataclass
class ParsedRow:
    analyte: str
    printed_name: str
    name_score: float
    line_text: str
    value: float | None = None
    value_text: str = ""
    value_conf: float = 0.0
    value_chars: tuple[Char, ...] = ()  # per-character confidences of the value (v2.1), if known
    unit: str | None = None  # display unit accepted for the analyte, when resolved
    unit_text: str = ""
    unit_conf: float = 0.0
    unit_exact: bool = False  # False when the unit was matched only approximately
    flag: str = ""  # "H", "L" or ""
    flag_normal: bool = False  # the lab printed an explicit "Normal" for this row
    flag_from_alternatives: bool = False  # (v2.1) flag recovered from the OCR's second choices
    range_low: float | None = None
    range_high: float | None = None
    range_high_exclusive: bool = False
    range_text: str = ""
    range_conf: float = 0.0
    issues: list[str] = field(default_factory=list)  # reasons the reading is uncertain


# --------------------------------------------------------------------------- lines

def group_lines(words: Sequence[Word], tolerance: float = 0.55) -> list[list[Word]]:
    """Group words into text lines by vertical centre; each line is sorted left to right."""
    if not words:
        return []
    heights = sorted(w.height for w in words)
    tol = tolerance * heights[len(heights) // 2]
    lines: list[list[Word]] = []
    centers: list[float] = []
    for w in sorted(words, key=lambda w: w.cy):
        if lines and abs(w.cy - centers[-1]) <= tol:
            lines[-1].append(w)
            line = lines[-1]
            centers[-1] = sum(x.cy for x in line) / len(line)
        else:
            lines.append([w])
            centers.append(w.cy)
    return [sorted(line, key=lambda w: w.left) for line in lines]


# --------------------------------------------------------------------------- tokens

_LEADER = re.compile(r"[.·…_]{2,}")


def clean_tokens(line: Sequence[Word]) -> list[Token]:
    """Drop leader dots and pure-punctuation noise; keep text and confidence."""
    out = []
    for w in line:
        whole = Token(w.text, w.conf, w.chars if len(w.chars) == len(w.text) else ())
        pos = 0
        for p in _LEADER.split(w.text):
            start = w.text.find(p, pos) if p else pos
            pos = start + len(p)
            lead = len(p) - len(p.lstrip())
            p = p.strip()
            if not p or not any(c.isalnum() or c in "%<>≤≥↑↓-–—~=" for c in p):
                continue
            out.append(whole.sub(start + lead, start + lead + len(p)))
    return out


def _strip_edges(s: str) -> str:
    return s.strip(_EDGE_PUNCT).rstrip(".")


def is_numeric_like(text: str) -> bool:
    """A token that is (or OCR-garbles) a number: digits, separators and digit look-alikes."""
    s = _strip_edges(text)
    if not s or not any(c.isdigit() for c in s) or any(c not in _NUMERIC_CHARS for c in s):
        return False
    core = [c for c in s if c not in ".,"]
    return sum(c.isdigit() for c in core) * 2 >= len(core)


def detect_decimal_comma(lines: Sequence[Sequence[Token]]) -> bool:
    """Whether the document writes decimals with a comma (unambiguous evidence only)."""
    comma = dot = 0
    for line in lines:
        for t in line:
            for m in re.finditer(r"\d([.,])(\d+)", t.text):
                sep, frac = m.group(1), m.group(2)
                if len(frac) == 3:
                    continue  # "1,234" / "1.234" can be thousands or decimals
                if sep == ",":
                    comma += 1
                else:
                    dot += 1
    return comma > dot


def parse_number(text: str, decimal_comma: bool) -> tuple[float | None, list[str]]:
    """Parse a printed number. Returns (value, issues); value is None when unreadable."""
    issues: list[str] = []
    s = _strip_edges(text)
    if any(c in _LOOKALIKE_CHARS for c in s):
        s = s.translate(DIGIT_LOOKALIKES)
        issues.append("letters read in place of digits")
    if not re.fullmatch(r"\d+(?:[.,]\d+)*", s):
        return None, issues + ["value not readable"]
    seps = re.findall(r"[.,]", s)
    if decimal_comma:
        if "." in seps:  # "1.234,5" style thousands
            s = s.replace(".", "")
            if s.count(",") > 1:
                return None, issues + ["value not readable"]
        s = s.replace(",", ".")
    else:
        if "," in seps:
            groups = s.split(".")[0].split(",")
            if all(len(g) == 3 for g in groups[1:]):
                s = s.replace(",", "")  # thousands separator
            else:
                return None, issues + ["value not readable"]
    if s.count(".") > 1:
        return None, issues + ["value not readable"]
    if len(s) > 1 and s[0] == "0" and s[1] != ".":
        issues.append("decimal separator may be missing")
    return float(s), issues


# --------------------------------------------------------------------------- names

def _is_junk(t: Token) -> bool:
    letters = sum(c.isalpha() for c in t.text)
    return letters == 0 or (len(t.text) <= 2 and t.conf < 40)


def _is_trailing_junk(t: Token) -> bool:
    """Leftovers of dot leaders between name and value ("seeeseee", conf near 0)."""
    return _is_junk(t) or t.conf < 50


def _name_spans(tokens: Sequence[Token]):
    """Candidate name spans: the full span, minus leading junk and/or trailing leader junk."""
    starts = [0]
    while starts[-1] < len(tokens) - 1 and _is_junk(tokens[starts[-1]]):
        starts.append(starts[-1] + 1)
    ends = [len(tokens)]
    while ends[-1] > 1 and _is_trailing_junk(tokens[ends[-1] - 1]):
        ends.append(ends[-1] - 1)
    for a in starts:
        for b in ends:
            if a < b:
                yield tokens[a:b]


def match_name(tokens: Sequence[Token]) -> tuple[str | None, float, str]:
    """Best analyte for the name tokens, after the v2.1 rules for different tests with similar
    names (see _BLOCKED_WORDS) and for high-sensitivity CRP."""
    key, score, text = _match_name(tokens)
    if key is None:
        return key, score, text
    norm = normalize_name(text)
    if _blocked(key, norm):
        return None, 0.0, ""
    if key == "crp" and _HS_CRP.search(norm):
        key = "hs_crp"
    return key, score, text


def _fix_oh(norm: str) -> str:
    """A normalized name with "0h" (the O of "25-OH" read as zero) as "oh"."""
    return re.sub(r"\b0h\b", "oh", norm)


def _blocked(key: str, norm: str) -> bool:
    words = set(norm.split())
    if key in _BLOCKED_NEW and words & _BLOCKED_ANY:
        return True
    if words & _BLOCKED_WORDS.get(key, frozenset()):
        return True
    if key == "vitamin_d":
        # A single fraction ("25-OH vitamin D2") is not the total; "D2 + D3" or "D3 ... total" is.
        fractions = words & {"d2", "d3"}
        if len(fractions) == 1 and "total" not in words:
            return True
        if "1" in words and "25" in words:  # "1,25(OH)2 D"
            return True
    return False


def _match_name(tokens: Sequence[Token]) -> tuple[str | None, float, str]:
    """Best analyte for the name tokens: (key, score, printed name).

    Only junk at the edges (stray marks, table borders, leader dots) may be dropped, never a
    real word: "Glycated hemoglobin" must not match "hemoglobin" by dropping "Glycated".
    When dropping a low-confidence edge token changes which test it is ("Hemoglobin A1Cc" with
    "A1Cc" barely read), the longer reading is kept but scored below the trust threshold, so the
    row is marked Check.
    """
    found: dict[str, tuple[float, str, int]] = {}  # analyte -> (score, printed name, span length)
    for span in _name_spans(tokens):
        key, score, text = _match_span(span)
        if key is None:
            continue
        if score >= 100.0 and len(span) == len(tokens):
            return key, score, text
        if key not in found or score > found[key][0]:
            found[key] = (score, text, len(span))
    if not found:
        return None, 0.0, ""
    if len(found) > 1:
        key = max(found, key=lambda k: (found[k][2], found[k][0]))
        score, text, _ = found[key]
        return key, min(score, NAME_MIN_SCORE - 0.1), text
    key, (score, text, _) = next(iter(found.items()))
    return key, score, text


def _match_span(span: Sequence[Token]) -> tuple[str | None, float, str]:
    text = " ".join(t.text for t in span)
    query = normalize_name(text)
    if not query:
        return None, 0.0, text
    if query in _NAMES:
        return _NAMES[query], 100.0, text
    variants = _name_variants(text)
    exact = {_NAMES[v] for v in variants if v in _NAMES}
    if len(exact) > 1:
        return None, 0.0, text  # "Hemoglobin (HbA1c)": the parts name different tests
    if exact:
        return exact.pop(), 98.0, text  # exact after dropping "(Hb)", ", serum", ...
    best: tuple[str | None, float, str] = (None, 0.0, text)
    for v in (query, *variants):
        if len(v) <= SHORT_NAME_LEN or _excluded(v):
            continue
        m = process.extractOne(v, _NAME_KEYS, scorer=_name_scorer, score_cutoff=NAME_MIN_SCORE)
        if m and len(m[0]) > SHORT_NAME_LEN and m[1] > best[1]:
            best = (_NAMES[m[0]], float(m[1]), text)
    return best


def _name_scorer(a: str, b: str, **kwargs) -> float:
    """Fuzzy ratio, also in sorted word order ("Cholesterol total" = "Total cholesterol")."""
    return max(fuzz.ratio(a, b, **kwargs), fuzz.token_sort_ratio(a, b, **kwargs))


def _excluded(query: str) -> bool:
    words = set(query.split())
    return bool(words & _EXCLUDED_NAME_WORDS) or any(p in query for p in _EXCLUDED_NAME_PHRASES)


def _name_variants(text: str) -> list[str]:
    """Normalized forms of a printed name without its parenthetical, qualifiers or comma tail."""
    out = []
    no_paren = re.sub(r"\([^)]*\)?", " ", text)
    out.append(normalize_name(no_paren))
    inner = re.findall(r"\(([^)]*)\)", text)
    if len(inner) == 1 and no_paren.strip():
        out.append(normalize_name(inner[0]))  # "AST (SGOT)": either name, they agree or not
    for base in (no_paren, no_paren.split(",")[0]):
        out.append(" ".join(_NAME_QUALIFIERS.sub(" ", normalize_name(base)).split()))
    # "1" read as l or I in "HbA1c" / "A1C": "HbAlc", "AIC".
    out += [re.sub(r"(?<=a)[il](?=c\b)", "1", v) for v in [normalize_name(text), *out]]
    # "1" read as l or I in "B12": "Bl2", "BI2" (v2.1).
    out += [re.sub(r"\bb[il]2\b", "b12", v) for v in out]
    # "O" read as zero in "25-OH": "25-0H" (v2.1).
    out += [_fix_oh(v) for v in out]
    return [v for v in dict.fromkeys(out) if v]


# --------------------------------------------------------------------------- units

def _fix_power(s: str) -> str:
    """"xl0%12/L", "10*°9/L" -> "10^12/L", "10^9/L"."""
    if re.search(r"[lIO]0", s):
        s = s.replace("l0", "10").replace("I0", "10").replace("O", "0")
    s = re.sub(r"(10)[%*°'\"x^]*(\d{1,2})(?=/)", r"\1^\2", s)
    return re.sub(r"^[xX×*~]", "", s)


# Clean-ups for common OCR confusions in units, applied cumulatively in this order.
# Each one only matters when the literal reading is not a valid unit for the test.
_UNIT_FIXES = (
    lambda s: re.split(r"[=~—–<>(_]|-(?=\D|$)", s)[0] or s,  # range debris: "mg/dL=<", "U/L_"
    _fix_power,
    lambda s: re.sub(r"oV/?", "ol/", s),  # "mmoVL" -> "mmol/L"
    lambda s: re.sub(r"/[I|1]$", "/L", s),  # "U/I" -> "U/L"
    lambda s: re.sub(r"^%[o0]$", "%", s),  # "%o" -> "%"
    lambda s: s[:-1] + "/" + s[-1] if re.fullmatch(r"[A-Za-zµμ]+[Ll]", s) else s,  # "UL" -> "U/L"
    lambda s: s.replace("|", "l"),
    lambda s: re.sub(r"(?<=[mnpµu])e/", "g/", s),  # "me/L" -> "mg/L" (g read as e)
    lambda s: re.sub(r"^meg/", "mcg/", s),  # "meg/dL" -> "mcg/dL" (c read as e)
    # The micro sign read as p, y, j or u: "pmol/L", "10^3/pL", "pIU/mL" -> µ. Tried last, so a
    # unit valid as printed (pmol/L for free T4) is never changed.
    lambda s: re.sub(r"(^|/)(?:pu|yu|p|y|j|u)(?=[A-Za-z])", r"\1µ", s),
)


def _unit_variants(raw: str) -> list[str]:
    """Deterministic clean-ups of a printed unit, most literal first."""
    s = raw.strip().strip("()[]|,;:").rstrip(".")
    out = [s]
    cumulative = s
    for fix in _UNIT_FIXES:
        out.append(fix(s))
        cumulative = fix(cumulative)
        out.append(cumulative)
    return list(dict.fromkeys(v for v in out if v))


def resolve_unit(key: str, raw: str) -> tuple[str | None, bool]:
    """(display unit, exact). exact is False for an approximate (fuzzy) match."""
    for v in _unit_variants(raw):
        if units.is_supported(key, v):
            return units.resolve_unit(key, v), True
    norm = units.normalize_unit(raw)
    if not norm:
        return None, False
    choices = {units.normalize_unit(u): u for u in units.units_for(key)}
    m = process.extractOne(norm, list(choices), scorer=fuzz.ratio, score_cutoff=70)
    if m:
        return choices[m[0]], False
    return None, False


# --------------------------------------------------------------------------- ranges

_NUM = r"\d+(?:[.,]\d+)*"


def parse_range(text: str, decimal_comma: bool) -> tuple[float | None, float | None, bool] | None:
    """Parse "12.0 - 16.0", "4.5 to 5.5", "< 200", ">= 40", "[<=5.6]". None if not a range."""
    s = text.strip().strip("()[]").strip()
    s = s.replace("<=", "≤").replace("=<", "≤").replace(">=", "≥").replace("=>", "≥")
    s = re.sub(r"(?<=\d)\s*(?:to|TO|To)\s*(?=\d)", "-", s)
    s = s.translate(_DASHES)
    s = re.sub(r"\s+", " ", s)

    def num(x: str) -> float | None:
        v, issues = parse_number(x, decimal_comma)
        return None if issues else v

    m = re.fullmatch(rf"({_NUM}) ?- ?({_NUM})", s)
    if m:
        lo, hi = num(m.group(1)), num(m.group(2))
        if lo is None or hi is None or not lo < hi:
            return None
        return lo, hi, False
    m = re.fullmatch(rf"(<=|≤|<|-?<) ?({_NUM})", s)
    if m:
        hi = num(m.group(2))
        return None if hi is None else (None, hi, m.group(1) in ("<", "-<"))
    m = re.fullmatch(rf"(>=|≥|>) ?({_NUM})", s)
    if m:
        lo = num(m.group(2))
        return None if lo is None else (lo, None, False)
    return None


# --------------------------------------------------------------------------- rows
#
# A result line is a test name followed, in any order, by: the value, an optional flag word
# (H/L/High/Low/Normal...), the unit, and the lab's printed range. Real reports print these
# columns in different orders (value-unit-range, value-flag-range-unit, value-flag-unit-range,
# ...), so each token after the name is classified by what it looks like, not by position.

_ORDINAL = {"st", "nd", "rd", "th"}
# A number (or a range) with a unit glued on: "44.9%", "5.9mmol/L", "12.0-16.0g/dL", "<200mg/dL".
_GLUED = re.compile(rf"^([<>≤≥=(\[]*{_NUM}(?:\s*[-–—]\s*{_NUM})?[)\]]?)([%A-Za-zµμ/].*)$")
_UNITISH = re.compile(r"[A-Za-zµμ%/]")
_DATE_OR_ID = re.compile(r"\d[-/.][A-Za-z]{3}[-/.]\d|\d:\d\d|\d{5,}|\d+/\d+/\d+")  # "07-Mar-18", IDs
_MAX_RANGE_TOKENS = 4  # "13.0", "-", "17.0", plus a bracket or operator split off


# A power-of-ten unit, possibly garbled: "10^9/L", "10%12/L", "103/µL", "x1043/uL".
_POWER_UNIT = re.compile(r"^[xX×*]?[1lI][0O]\W*\d{0,2}\W*/")


def _split_glued(tokens: Sequence[Token], key: str) -> list[Token]:
    out: list[Token] = []
    for t in tokens:
        m = _GLUED.match(t.text)
        if (m and not is_numeric_like(t.text) and m.group(2).lower() not in _ORDINAL
                and not _POWER_UNIT.match(t.text) and exact_unit(key, t.text) is None):
            out += [t.sub(0, m.end(1)), t.sub(m.start(2))]
        else:
            out.append(t)
    return out


# Name words that OCR-look like numbers (D read as 0): "Vitamin D2", "Vitamin D3, 25-hydroxy" (v2.1).
_NAME_DIGIT_WORDS = frozenset({"d2", "d3"})


def _starts_value(t: Token) -> bool:
    """Where the name ends: a number, a glued number, or the start of a range."""
    if t.text.strip(",.;:()[]").lower() in _NAME_DIGIT_WORDS:
        return False
    if is_numeric_like(t.text):
        return True
    s = t.text.lstrip("([")
    m = re.match(r"\d+([A-Za-z]*)", s)
    if m:
        return m.group(1).lower() not in _ORDINAL
    return bool(s) and s[0] in "<>≤≥" and any(c.isdigit() for c in s)


def _flag_of(t: Token) -> str | None:
    """"H", "L", "N" for a flag word, "" for a flag qualifier, None for anything else."""
    s = t.text.upper().strip(".,:;'\"“”‘’`()[]")
    if s in FLAGS:
        return FLAGS[s]
    if s in FLAG_QUALIFIERS:
        return ""
    for q in FLAG_QUALIFIERS:  # glued: "VeryHigh"
        if s.startswith(q) and len(s) > len(q) + 1 and s[len(q):] in FLAGS:
            return FLAGS[s[len(q):]]
    # A garbled flag word ("Nomal", "Hign"): not a unit, but too uncertain to use as a flag.
    if len(s) >= 4 and s.isalpha() and process.extractOne(s, _FLAG_WORDS, scorer=fuzz.ratio, score_cutoff=75):
        return ""
    return None


# OCR-tolerant flags (v2.1): an italic, tilted or blurred flag is often read as another short
# token ("H*" as "He", "H" as "i"). Tesseract's LSTM still offers the flag's characters as
# alternatives; a candidate at or above this confidence (0-100) is considered. Tuned on dev21.
FLAG_ALT_MIN = 40.0
_FLAG_ALT_MAX_LEN = 3


def flag_from_alternatives(t: Token) -> str | None:
    """"H" or "L" when the token's strong per-character alternatives spell a flag in exactly one
    direction; None otherwise (no alternatives, ambiguous, or never a flag)."""
    if not t.chars or len(t.chars) > _FLAG_ALT_MAX_LEN or any(c.text.isdigit() for c in t.chars):
        return None
    options = [{c.text} | {a for a, conf in c.alternatives if conf >= FLAG_ALT_MIN} for c in t.chars]
    found = set()
    for combo in itertools.product(*options):
        f = FLAGS.get("".join(combo).upper())
        if f in ("H", "L"):
            found.add(f)
    return found.pop() if len(found) == 1 else None


def _find_ranges(rest: Sequence[Token], decimal_comma: bool) -> list[tuple[int, int, tuple]]:
    """Token spans [i, j) that parse as a printed range, left to right, never overlapping."""
    spans = []
    i = 0
    while i < len(rest):
        for n in range(min(_MAX_RANGE_TOKENS, len(rest) - i), 0, -1):
            text = " ".join(t.text for t in rest[i:i + n])
            if "/" in text or not any(c.isdigit() for c in text):
                continue  # "10^9/L" is a unit; ranges never contain a slash
            parsed = parse_range(text, decimal_comma)
            if parsed is not None:
                spans.append((i, i + n, parsed))
                i += n
                break
        else:
            i += 1
    return spans


def exact_unit(key: str, raw: str) -> str | None:
    """The display unit when ``raw`` (or a deterministic clean-up of it) is valid for the test."""
    for v in _unit_variants(raw):
        if units.is_supported(key, v):
            return units.resolve_unit(key, v)
    return None


def _unit_runs(rest: Sequence[Token], kinds: Sequence[str]) -> list[list[Token]]:
    """Maximal runs of unclassified tokens that could be (part of) a unit."""
    runs: list[list[Token]] = []
    cur: list[Token] = []
    for t, k in zip(rest, kinds):
        if k == "" and _UNITISH.search(t.text) and not _DATE_OR_ID.search(t.text):
            cur.append(t)
        else:
            if cur:
                runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return runs


def _choose_unit(key: str, runs: list[list[Token]]) -> tuple[list[Token], str | None, bool]:
    """(tokens, display unit, exact). An exact unit anywhere on the line wins; otherwise the
    first unit-like run is matched approximately (and the row will be marked Check)."""
    for run in runs:
        cands = [run] + ([[t] for t in run] if len(run) > 1 else [])
        for c in cands:
            u = exact_unit(key, "".join(t.text for t in c))
            if u is not None:
                return c, u, True
    for run in runs:
        text = "".join(t.text for t in run)
        if len(run) == 1 and text.isalpha() and len(text) > 6:
            continue  # a plain word ("Calculated"), not a unit
        u, exact = resolve_unit(key, text)
        return run, u, exact
    return [], None, False


def parse_line(tokens: Sequence[Token], decimal_comma: bool) -> ParsedRow | None:
    """Parse one line into a row, or None when it is not a test result line."""
    tokens = list(tokens)
    idx = next((i for i, t in enumerate(tokens) if i > 0 and _starts_value(t)), None)
    if idx is None:
        return None
    # A name that itself contains a number-like word ("Vitamin B12", "Vitamin D (25-OH)",
    # "Estradiol E2"): keep that word in the name when the longer name is a known name (v2.1).
    # Only a full known name counts, and only words with a letter are kept: a value is never
    # swallowed ("Ferritin, serum 45" matches "ferritin" only after dropping its comma tail).
    for j in range(min(len(tokens) - 1, idx + 2), idx, -1):
        if (all(any(c.isalpha() for c in t.text) for t in tokens[idx:j])
                and _fix_oh(normalize_name(" ".join(t.text for t in tokens[:j]))) in _NAMES):
            idx = j
            break
    name_toks, rest = tokens[:idx], tokens[idx:]
    # A unit printed between the name and the value ("Glucose mg/dL 84") is not part of the name.
    while len(name_toks) > 1 and re.search(r"[/%^]", name_toks[-1].text):
        rest.insert(0, name_toks.pop())
    key, score, printed = match_name(name_toks)
    if key is None:
        return None
    rest = _split_glued(rest, key)
    row = ParsedRow(analyte=key, printed_name=printed, name_score=score,
                    line_text=" ".join(t.text for t in tokens))

    kinds = [""] * len(rest)  # "", "range", "value", "flag"
    ranges = _find_ranges(rest, decimal_comma)
    for a, b, _ in ranges:
        kinds[a:b] = ["range"] * (b - a)

    # Value: the first number that is not part of a range. A space can split thousands in
    # decimal-comma reports ("6 800").
    vi = next((i for i, t in enumerate(rest) if kinds[i] == "" and is_numeric_like(t.text)), None)
    if vi is None:
        # A value with debris attached ("60.6_", "202,——sC«sTW/L"): keep the leading number;
        # debris with letters or digits makes the reading uncertain.
        for i, t in enumerate(rest):
            m = re.match(r"^[(\[]*(\d[\d.,]*?)[.,]?([^\d.,].*)$", t.text) if kinds[i] == "" else None
            if m:
                rest[i] = t.sub(m.start(1), m.end(1))
                if any(c.isalnum() for c in m.group(2)):
                    row.issues.append("value printed with unexpected characters")
                vi = i
                break
    if vi is None:
        return None
    vtoks = [rest[vi]]
    kinds[vi] = "value"
    if (decimal_comma and vi + 1 < len(rest) and kinds[vi + 1] == ""
            and re.fullmatch(r"\d{1,3}", rest[vi].text) and re.fullmatch(r"\d{3}(?:,\d+)?", rest[vi + 1].text)):
        vtoks.append(rest[vi + 1])
        kinds[vi + 1] = "value"
    row.value_text = "".join(t.text for t in vtoks)
    row.value_conf = min(t.conf for t in vtoks)
    if all(t.chars for t in vtoks):
        row.value_chars = tuple(c for t in vtoks for c in t.chars)
    row.value, issues = parse_number(row.value_text, decimal_comma)
    row.issues += issues
    # Other numbers (a previous result, a second column) are neither unit nor flag.
    for i, t in enumerate(rest):
        if kinds[i] == "" and is_numeric_like(t.text):
            kinds[i] = "number"

    # Flags. A lone "L" right after "mmol/" is the end of a unit, not a Low flag.
    for i, t in enumerate(rest):
        if kinds[i] != "":
            continue
        f = _flag_of(t)
        if f is None:
            continue
        if f in ("L", "H") and len(t.text) == 1 and i > 0 and kinds[i - 1] == "" \
                and exact_unit(key, rest[i - 1].text + t.text) is not None:
            continue
        kinds[i] = "flag"
        if f in ("H", "L") and not row.flag:
            row.flag = f
        elif f == "N":
            row.flag_normal = True
    # A flag misread as another short token: only right after the value, only when no flag was
    # read, and never a token that is (part of) a unit for this test.
    if not row.flag and vi + 1 < len(rest) and kinds[vi + 1] == "":
        t = rest[vi + 1]
        f = flag_from_alternatives(t)
        if f and exact_unit(key, t.text) is None:
            kinds[vi + 1] = "flag"
            row.flag, row.flag_from_alternatives = f, True

    unit_toks, row.unit, row.unit_exact = _choose_unit(key, _unit_runs(rest, kinds))
    if unit_toks:
        row.unit_text = "".join(t.text for t in unit_toks)
        row.unit_conf = min(t.conf for t in unit_toks)

    if ranges:
        a, b, parsed = ranges[0]
        row.range_low, row.range_high, row.range_high_exclusive = parsed
        row.range_text = " ".join(t.text for t in rest[a:b]).strip("()[] ")
        row.range_conf = min(t.conf for t in rest[a:b])
    return row


def _join_wrapped(lines: list[list[Token]]) -> list[list[Token]]:
    """Join a line that holds only a test name with the next line when that one starts with
    the value (the name wrapped, or was printed slightly above its row)."""
    out: list[list[Token]] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if (i + 1 < len(lines) and lines[i] and lines[i + 1]
                and not any(_starts_value(t) for t in line[1:])
                and _starts_value(lines[i + 1][0])
                and match_name(line)[0] is not None):
            out.append(line + lines[i + 1])
            i += 2
            continue
        out.append(line)
        i += 1
    return out


def parse_words(words: Sequence[Word]) -> list[ParsedRow]:
    """Parse all result rows from OCR words. One row per analyte (the best name match wins)."""
    lines = [clean_tokens(line) for line in group_lines(words)]
    decimal_comma = detect_decimal_comma(lines)
    rows: dict[str, ParsedRow] = {}
    for tokens in _join_wrapped(lines):
        row = parse_line(tokens, decimal_comma)
        if row is None:
            continue
        prev = rows.get(row.analyte)
        if prev is None or row.name_score > prev.name_score:
            rows[row.analyte] = row
    return list(rows.values())
