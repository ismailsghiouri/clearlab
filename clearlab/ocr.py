"""OCR: image preprocessing and Tesseract with word-level confidence.

Preprocessing (each step can be switched off for ablations):
    grayscale -> upscale small text -> denoise -> deskew -> adaptive threshold

Tesseract runs with language "eng". The result is a flat list of words with their
bounding boxes and Tesseract's confidence (0-100); grouping into lines happens in
clearlab.parse.
"""

from __future__ import annotations

import html
import io
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageOps

LANG = "eng"
# Single uniform block of text: keeps each printed table row on one Tesseract line.
TESSERACT_CONFIG = "--oem 1 --psm 6 -c preserve_interword_spaces=1"

_WINDOWS_DEFAULTS = (
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")),
)


def _configure_tesseract() -> None:
    """Point pytesseract at the binary: $TESSERACT_CMD, then PATH, then Windows defaults."""
    cmd = os.environ.get("TESSERACT_CMD") or shutil.which("tesseract")
    if not cmd:
        cmd = next((str(p) for p in _WINDOWS_DEFAULTS if p.exists()), None)
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd


_configure_tesseract()
# One thread per Tesseract call: deterministic and lets the evaluation run in parallel.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")


class OcrUnavailable(RuntimeError):
    """Raised when the Tesseract binary cannot be found."""


@dataclass(frozen=True)
class Char:
    """One recognised character (v2.1): its confidence and the LSTM's other candidates."""

    text: str
    conf: float  # 0-100
    alternatives: tuple[tuple[str, float], ...] = ()  # (character, confidence 0-100), best first


@dataclass(frozen=True)
class Word:
    text: str
    conf: float  # Tesseract word confidence, 0-100
    left: int
    top: int
    width: int
    height: int
    # Per-character confidences (v2.1), when they line up one-to-one with ``text``; else empty.
    chars: tuple[Char, ...] = ()

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def cy(self) -> float:
        return self.top + self.height / 2


@dataclass(frozen=True)
class Preprocess:
    """Preprocessing switches and parameters (tuned on the dev split only)."""

    upscale: bool = True
    target_text_height: float = 34.0  # px height of a typical lowercase+cap glyph after scaling
    max_scale: float = 3.0
    denoise: bool = True
    deskew: bool = True
    max_skew_deg: float = 5.0
    threshold: bool = True
    block_size_frac: float = 1.2  # adaptive-threshold window, in text heights
    threshold_c: int = 12
    remove_leaders: bool = True


DEFAULT_PREPROCESS = Preprocess()
NO_PREPROCESS = Preprocess(upscale=False, denoise=False, deskew=False, threshold=False, remove_leaders=False)


@dataclass
class OcrResult:
    words: list[Word]
    scale: float = 1.0
    skew_deg: float = 0.0
    steps: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- loading

def load_image(source) -> np.ndarray:
    """Load a photo (path, bytes, file-like, PIL image or array) as an RGB uint8 array.

    PDFs are rendered (first page only, 200 dpi).
    """
    if isinstance(source, np.ndarray):
        arr = source
        if arr.ndim == 2:
            arr = cv2.cvtColor(arr, cv2.COLOR_GRAY2RGB)
        return arr[..., :3].astype(np.uint8)
    if isinstance(source, Image.Image):
        return np.asarray(source.convert("RGB"))
    if isinstance(source, (str, Path)):
        data = Path(source).read_bytes()
    elif isinstance(source, (bytes, bytearray)):
        data = bytes(source)
    else:  # file-like (e.g. Streamlit UploadedFile)
        data = source.getvalue() if hasattr(source, "getvalue") else source.read()
    if data[:5] == b"%PDF-":
        return _render_pdf(data)
    img = Image.open(io.BytesIO(data))
    try:
        img = ImageOps.exif_transpose(img)  # phone photos carry their rotation in EXIF
    except Exception:  # noqa: BLE001 - a bad EXIF block must not stop the reading
        pass
    return np.asarray(img.convert("RGB"))


def _render_pdf(data: bytes) -> np.ndarray:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    try:
        page = pdf[0]
        img = page.render(scale=200 / 72).to_pil()
    finally:
        pdf.close()
    return np.asarray(img.convert("RGB"))


# --------------------------------------------------------------------------- preprocessing

def to_gray(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) if rgb.ndim == 3 else rgb


def estimate_text_height(gray: np.ndarray) -> float | None:
    """Median height of character-like connected components (ink on paper), in px."""
    binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if n <= 1:
        return None
    h = stats[1:, cv2.CC_STAT_HEIGHT]
    w = stats[1:, cv2.CC_STAT_WIDTH]
    area = stats[1:, cv2.CC_STAT_AREA]
    keep = (h >= 6) & (h <= 200) & (w <= 3 * h) & (area >= 12)
    if keep.sum() < 20:
        return None
    return float(np.median(h[keep]))


def estimate_skew(gray: np.ndarray, max_deg: float = 5.0) -> float:
    """Skew angle in degrees (positive = counter-clockwise text), by projection-profile search.

    The page is rotated over a range of angles; the angle whose horizontal ink profile is
    sharpest (highest variance of row sums) is the one where text lines are horizontal.
    """
    small = gray
    if max(gray.shape) > 1200:
        f = 1200 / max(gray.shape)
        small = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    ink = cv2.adaptiveThreshold(small, 1, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 15)
    h, w = ink.shape
    center = (w / 2, h / 2)

    def score(angle: float) -> float:
        m = cv2.getRotationMatrix2D(center, angle, 1.0)
        rot = cv2.warpAffine(ink, m, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
        return float(np.var(rot.sum(axis=1, dtype=np.float64)))

    best = 0.0
    for step, span in ((0.5, max_deg), (0.1, 0.5), (0.02, 0.1)):
        angles = np.arange(best - span, best + span + 1e-9, step)
        best = float(max(angles, key=score))
    return best


def rotate(gray: np.ndarray, angle: float) -> np.ndarray:
    h, w = gray.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    border = int(np.median(np.concatenate([gray[0], gray[-1], gray[:, 0], gray[:, -1]])))
    return cv2.warpAffine(gray, m, (w, h), flags=cv2.INTER_CUBIC, borderValue=border)


def preprocess(rgb: np.ndarray, p: Preprocess = DEFAULT_PREPROCESS) -> tuple[np.ndarray, OcrResult]:
    """Return the image handed to Tesseract and a result shell recording what was done."""
    out = OcrResult(words=[])
    gray = to_gray(rgb)
    out.steps.append("grayscale")
    text_h = estimate_text_height(gray)

    if p.upscale and text_h:
        scale = min(p.max_scale, p.target_text_height / text_h)
        if scale > 1.05:
            gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            out.scale = scale
            text_h *= scale
            out.steps.append(f"upscale x{scale:.2f}")

    if p.denoise:
        # Edge-preserving smoothing: removes sensor/JPEG noise without eating thin strokes.
        gray = cv2.bilateralFilter(gray, 7, 40, 7)
        out.steps.append("denoise")

    if p.deskew:
        angle = estimate_skew(gray, p.max_skew_deg)
        if abs(angle) >= 0.1:
            gray = rotate(gray, angle)
            out.skew_deg = angle
            out.steps.append(f"deskew {angle:+.2f} deg")

    if p.threshold:
        block = int((text_h or 20) * p.block_size_frac) | 1
        block = max(block, 15)
        gray = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY,
                                     block, p.threshold_c)
        out.steps.append("adaptive threshold")
        if p.remove_leaders and text_h:
            n = remove_leader_dots(gray, text_h)
            if n:
                out.steps.append(f"removed {n} leader dots")
    return gray, out


def remove_leader_dots(binary: np.ndarray, text_h: float, min_run: int = 4) -> int:
    """Erase dot leaders ("Glucose ........ 84") in place; returns the number of dots removed.

    Tesseract reads leader dots as letters ("ceeess"). A leader is a run of at least
    ``min_run`` tiny, evenly spaced blobs on one baseline. Isolated dots (decimal points,
    the dot of an "i") are never part of such a run, so they are kept.
    """
    ink = (binary < 128).astype(np.uint8)
    n, labels, stats, cent = cv2.connectedComponentsWithStats(ink, connectivity=8)
    if n <= 1:
        return 0
    h, w = stats[1:, cv2.CC_STAT_HEIGHT], stats[1:, cv2.CC_STAT_WIDTH]
    small = np.flatnonzero((h <= 0.3 * text_h) & (w <= 0.3 * text_h) & (stats[1:, cv2.CC_STAT_AREA] >= 2)) + 1
    if len(small) < min_run:
        return 0
    order = sorted(small, key=lambda i: (round(cent[i][1] / (0.25 * text_h)), cent[i][0]))
    removed = 0
    run = [order[0]]

    def flush(run: list[int]) -> int:
        if len(run) < min_run:
            return 0
        for i in run:
            x, y, ww, hh = stats[i, :4]
            binary[y:y + hh, x:x + ww][labels[y:y + hh, x:x + ww] == i] = 255
        return len(run)

    for i in order[1:]:
        prev = run[-1]
        same_row = abs(cent[i][1] - cent[prev][1]) <= 0.2 * text_h
        close = 0 < cent[i][0] - cent[prev][0] <= 1.0 * text_h
        if same_row and close:
            run.append(i)
        else:
            removed += flush(run)
            run = [i]
    removed += flush(run)
    return removed


# --------------------------------------------------------------------------- OCR

# Per-character output (v2.1): hOCR with character boxes and the LSTM's candidate characters.
# It is written by the same Tesseract run as the TSV words, so the words themselves do not change.
CHAR_CONFIG = "-c hocr_char_boxes=1 -c lstm_choice_mode=2"


def run_tesseract(img: np.ndarray, config: str = TESSERACT_CONFIG, chars: bool = True) -> list[Word]:
    """Words with Tesseract's confidence; with ``chars``, also per-character confidences."""
    try:
        if chars:
            tsv, hocr = _tesseract_tsv_and_hocr(img, config)
            data = pytesseract.pytesseract.file_to_dict(tsv, "\t", -1)
        else:
            hocr = ""
            data = pytesseract.image_to_data(img, lang=LANG, config=config,
                                             output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractNotFoundError as e:
        raise OcrUnavailable("Tesseract is not installed or not on PATH") from e
    char_info = parse_hocr_chars(hocr) if hocr else {}
    words = []
    for i, text in enumerate(data["text"]):
        text = (str(text) if text is not None else "").strip()
        conf = float(data["conf"][i])
        if not text or conf < 0:
            continue
        box = (int(data["left"][i]), int(data["top"][i]), int(data["width"][i]), int(data["height"][i]))
        cs = char_info.get(box, ())
        if "".join(c.text for c in cs) != text:
            cs = ()
        words.append(Word(text, conf, *box, chars=cs))
    return words


def _tesseract_tsv_and_hocr(img: np.ndarray, config: str) -> tuple[str, str]:
    """Run Tesseract once and return its TSV and hOCR outputs."""
    import subprocess
    import tempfile

    cmd = pytesseract.pytesseract.tesseract_cmd
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in.png")
        Image.fromarray(img).save(src)
        base = os.path.join(tmp, "out")
        args = [cmd, src, base, "-l", LANG, *config.split(), *CHAR_CONFIG.split(), "tsv", "hocr"]
        try:
            proc = subprocess.run(args, capture_output=True,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except FileNotFoundError as e:
            raise pytesseract.TesseractNotFoundError() from e
        if proc.returncode != 0:
            raise pytesseract.TesseractError(proc.returncode, proc.stderr.decode("utf-8", "replace"))
        with open(base + ".tsv", encoding="utf-8") as f:
            tsv = f.read()
        with open(base + ".hocr", encoding="utf-8") as f:
            hocr = f.read()
    return tsv, hocr


_HOCR_WORD = re.compile(r"<span class='ocrx_word'[^>]*title='bbox (\d+) (\d+) (\d+) (\d+);[^']*'>")
_HOCR_CHAR = re.compile(r"<span class='ocrx_cinfo' title='x_bboxes [^;]*; x_conf ([\d.]+)'>(.*?)</span>")
_HOCR_CHOICE = re.compile(r"<span class='ocrx_cinfo' id='choice_[^']*' title='x_confs ([\d.]+)'>(.*?)</span>")
_HOCR_CHOICES_START = "<span class='ocrx_cinfo' id='lstm_choices_"


def parse_hocr_chars(hocr: str) -> dict[tuple[int, int, int, int], tuple[Char, ...]]:
    """Per-character confidences and candidates from hOCR, keyed by word box (left, top, w, h)."""
    out: dict[tuple[int, int, int, int], tuple[Char, ...]] = {}
    starts = [(m.start(), m) for m in _HOCR_WORD.finditer(hocr)]
    for n, (pos, m) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(hocr)
        body = hocr[m.end():end]
        x0, y0, x1, y1 = map(int, m.groups())
        chars: list[Char] = []
        # Each character span is followed by its own block of LSTM choices (if any).
        pieces = list(_HOCR_CHAR.finditer(body))
        for k, cm in enumerate(pieces):
            stop = pieces[k + 1].start() if k + 1 < len(pieces) else len(body)
            block = body[cm.end():stop]
            alts: tuple[tuple[str, float], ...] = ()
            if _HOCR_CHOICES_START in block:
                alts = tuple(sorted(((html.unescape(t), float(c)) for c, t in _HOCR_CHOICE.findall(block)),
                                    key=lambda a: -a[1]))
            chars.append(Char(html.unescape(cm.group(2)), float(cm.group(1)), alts))
        out[(x0, y0, x1 - x0, y1 - y0)] = tuple(chars)
    return out


def read_words(source, p: Preprocess = DEFAULT_PREPROCESS) -> OcrResult:
    """Load, preprocess and OCR an image. Word coordinates refer to the preprocessed image."""
    rgb = load_image(source)
    img, result = preprocess(rgb, p)
    result.words = run_tesseract(img)
    return result
