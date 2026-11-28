"""Turn OCR words into result rows: test name, value, unit, flag and the lab's printed range.

The parser never fixes a reading silently. When it has to repair something (an "O" read
in place of a "0", a unit that only approximately matches), the row records the issue so
the pipeline can mark it "Check".
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from rapidfuzz import fuzz, process

from clearlab import units
from clearlab.analytes import all_names, normalize_name
from clearlab.ocr import Word

# Name matching: fuzzy ratio (0-100) on normalized names.
NAME_MIN_SCORE = 84.0
SHORT_NAME_LEN = 4  # normalized names this short must match exactly (ALT vs AST, TG vs TC)

FLAGS = {"H": "H", "HH": "H", "HI": "H", "HIGH": "H", "L": "L", "LL": "L", "LO": "L", "LOW": "L",
         "*H": "H", "H*": "H", "*L": "L", "L*": "L", "↑": "H", "↓": "L"}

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


@dataclass
class ParsedRow:
    analyte: str
    printed_name: str
    name_score: float
    line_text: str
    value: float | None = None
    value_text: str = ""
    value_conf: float = 0.0
    unit: str | None = None  # display unit accepted for the analyte, when resolved
    unit_text: str = ""
    unit_conf: float = 0.0
    unit_exact: bool = False  # False when the unit was matched only approximately
    flag: str = ""  # "H", "L" or ""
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
        parts = [p for p in _LEADER.split(w.text) if p]
        for p in parts:
            p = p.strip()
            if not p or not any(c.isalnum() or c in "%<>≤≥↑↓-–—~=" for c in p):
                continue
            out.append(Token(p, w.conf))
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
    """Best analyte for the name tokens: (key, score, printed name).

    Only junk at the edges (stray marks, table borders, leader dots) may be dropped, never a
    real word: "Glycated hemoglobin" must not match "hemoglobin" by dropping "Glycated".
    """
    best: tuple[str | None, float, str] = (None, 0.0, "")
    for span in _name_spans(tokens):
        text = " ".join(t.text for t in span)
        query = normalize_name(text)
        if not query:
            continue
        if query in _NAMES:
            return _NAMES[query], 100.0, text
        if len(query) > SHORT_NAME_LEN:
            m = process.extractOne(query, _NAME_KEYS, scorer=fuzz.ratio, score_cutoff=NAME_MIN_SCORE)
            if m and len(m[0]) > SHORT_NAME_LEN and m[1] > best[1]:
                best = (_NAMES[m[0]], float(m[1]), text)
    return best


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
    """Parse "12.0 - 16.0", "< 200", ">= 40" (with optional brackets). None if not a range."""
    s = text.translate(_DASHES).strip().strip("()[]")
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

def _starts_range(t: Token) -> bool:
    s = t.text.lstrip("([")
    if "/" in s:  # "10^9/L" is a unit; ranges never contain a slash
        return False
    return bool(s) and (s[0].isdigit() or s[0] in "<>≤≥")


_GLUED_UNIT = re.compile(r"^(\d[\d.,]*)([%A-Za-zµμ][^\s]*)$")


def parse_line(tokens: Sequence[Token], decimal_comma: bool) -> ParsedRow | None:
    """Parse one line into a row, or None when it is not a test result line."""
    tokens = list(tokens)
    idx = None
    for i, t in enumerate(tokens):
        if i == 0:
            continue
        if is_numeric_like(t.text):
            idx = i
            break
        m = _GLUED_UNIT.match(t.text)
        if m:  # value with the unit glued on: "44.9%", "5.9mmol/L"
            tokens[i:i + 1] = [Token(m.group(1), t.conf), Token(m.group(2), t.conf)]
            idx = i
            break
    if idx is None:
        return None
    key, score, printed = match_name(tokens[:idx])
    if key is None:
        return None
    line_text = " ".join(t.text for t in tokens)
    row = ParsedRow(analyte=key, printed_name=printed, name_score=score, line_text=line_text)

    # Value (a space can split thousands in decimal-comma reports: "6 800").
    vtoks = [tokens[idx]]
    j = idx + 1
    if (decimal_comma and j < len(tokens) and re.fullmatch(r"\d{1,3}", tokens[idx].text)
            and re.fullmatch(r"\d{3}(?:,\d+)?", tokens[j].text)):
        vtoks.append(tokens[j])
        j += 1
    row.value_text = "".join(t.text for t in vtoks)
    row.value_conf = min(t.conf for t in vtoks)
    row.value, issues = parse_number(row.value_text, decimal_comma)
    row.issues += issues

    # Flag, unit, range (then an optional repeated unit after the range).
    rest = list(tokens[j:])
    unit_toks: list[Token] = []
    k = 0
    while k < len(rest) and not _starts_range(rest[k]):
        flag = FLAGS.get(rest[k].text.upper().strip(".,"))
        if flag and not unit_toks and not row.flag:
            row.flag = flag
        else:
            unit_toks.append(rest[k])
        k += 1
    range_toks = rest[k:]
    # Drop a unit repeated after the range ("12.0 - 16.0 g/dL").
    while range_toks and not any(c.isdigit() for c in range_toks[-1].text):
        range_toks = range_toks[:-1]

    if unit_toks:
        row.unit_text = "".join(t.text for t in unit_toks)
        row.unit_conf = min(t.conf for t in unit_toks)
        row.unit, row.unit_exact = resolve_unit(key, row.unit_text)

    if range_toks:
        rtext = " ".join(t.text for t in range_toks)
        parsed = parse_range(rtext, decimal_comma)
        # A unit can be glued to the end of the range ("12.0-16.0g/dL"): retry without it.
        if parsed is None:
            m = re.match(rf"^(.*?{_NUM})\s*([A-Za-zµμ%/^*\d]*[A-Za-zµμ%/][A-Za-zµμ%/^*\d]*)\)?$", rtext)
            if m:
                parsed = parse_range(m.group(1), decimal_comma)
        if parsed is not None:
            row.range_low, row.range_high, row.range_high_exclusive = parsed
            row.range_text = rtext.strip("()[] ")
            row.range_conf = min(t.conf for t in range_toks)
    return row


def parse_words(words: Sequence[Word]) -> list[ParsedRow]:
    """Parse all result rows from OCR words. One row per analyte (the best name match wins)."""
    lines = [clean_tokens(line) for line in group_lines(words)]
    decimal_comma = detect_decimal_comma(lines)
    rows: dict[str, ParsedRow] = {}
    for tokens in lines:
        row = parse_line(tokens, decimal_comma)
        if row is None:
            continue
        prev = rows.get(row.analyte)
        if prev is None or row.name_score > prev.name_score:
            rows[row.analyte] = row
    return list(rows.values())
