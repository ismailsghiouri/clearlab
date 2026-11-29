# ClearLab

ClearLab reads a photo or PDF of a blood test report and explains each result in plain
English: what the test measures, whether the value is within the reference range for your
age and sex, and what to ask your doctor. It never gives a diagnosis or treatment advice.
When it is not sure it read a value correctly, it says **Check** instead of guessing.

**Live app:** https://clearlab-frxzvdksz4gcszkkdecaje.streamlit.app/ (Streamlit Community Cloud;
it may take a minute to wake up)

Built for the Devpost "AI for Medicine" hackathon.

## Who it is for

Adults (18 and over) who have received their own blood test results and want to understand
them before talking with their doctor. Reference ranges are adult ranges only: for anyone
under 18, ClearLab reads the values but does not compare them with a range.

ClearLab is an educational tool, not a medical device. It does not replace your doctor.

## What it does

1. **Read (OCR).** Tesseract (`eng`) reads the image, after preprocessing: grayscale,
   upscaling small text, denoising, deskewing, adaptive thresholding and removal of dot leaders.
   PDFs are rendered (page 1, 200 dpi).
2. **Extract.** A rule-based parser finds the test name (fuzzy matching against 23 supported
   tests and their common aliases), the value, the unit, the lab's H/L flag and the lab's printed
   range.
3. **Convert.** Each value is converted to the test's canonical unit (e.g. mmol/L to mg/dL).
4. **Compare.** In code, never by an LLM: the value is compared with the lab's printed range
   when it was read confidently and agrees with the cited range; otherwise with the cited ABIM
   range for the person's age and sex (`data/reference_ranges.csv`, each row with its source).
5. **Explain.** Fixed plain-English text (written in advance, not generated) for each test and status (Low, Normal, High,
   Check). No diagnosis, no treatment advice.
6. **Flag.** A row is marked **Check** when the reading is uncertain: low OCR confidence; a
   repaired or unreadable value; a missing or unrecognized unit; a physiologically implausible
   value; a value more than 5x beyond the range that would fit with the decimal point moved one
   place; or a lab H/L flag that disagrees with the computed status.

Supported tests: hemoglobin, hematocrit, red and white blood cells, platelets, MCV, ferritin,
iron, glucose, HbA1c, total/LDL/HDL cholesterol, triglycerides, creatinine, BUN, urea, ALT,
AST, GGT, total bilirubin, TSH and free T4.

## How to run locally

Requirements: Python 3.11 and Tesseract OCR 5 with English data.

```bash
# Tesseract
#   Windows: install from https://github.com/UB-Mannheim/tesseract/wiki
#   macOS:   brew install tesseract
#   Debian/Ubuntu: sudo apt-get install tesseract-ocr tesseract-ocr-eng

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501, then click **Try a sample report** or upload a report image or PDF.

Or with Docker:

```bash
docker build -t clearlab .
docker run -p 8501:8501 clearlab
```

## Dependencies and configuration

Pinned in `requirements.txt`: streamlit 1.59.2, pytesseract 0.3.13, opencv-python-headless
5.1.0.95, numpy 2.4.6, pillow 12.3.0, pypdfium2 5.15.2, rapidfuzz 3.14.6, pytest 9.1.1.
System packages (`packages.txt` for Streamlit Community Cloud, `Dockerfile`): `tesseract-ocr`, `tesseract-ocr-eng`.

Configuration:

- `TESSERACT_CMD`: path to the Tesseract binary, if it is not on `PATH` (on Windows the
  default install folder is also tried).
- `.streamlit/config.toml`: theme, 10 MB upload limit, usage statistics disabled.

No API keys, no network calls at runtime. Uploaded images are processed in memory and not
stored.

## How to reproduce the evaluation

```bash
python -m pytest                                   # unit tests
python -m eval.generate --check                    # synthetic reports (fixed seed), checked against
                                                   # eval/expected_manifest.json
python -m eval.evaluate                            # dev split, all configurations
python -m eval.external.fetch                      # download the external sample reports
python -m eval.evaluate --split external           # external set
python -m eval.evaluate --split test --final       # held-out test split
```

Results go to `eval/results/<split>.json` and are merged into `eval/results.json` (with the
git commit and Tesseract version). The final numbers below come from a single run at the git
tag `eval-freeze`. No tuning was done after that tag.

**Data.** 150 synthetic reports (50 dev, 100 test) produced by `eval/generate.py` with a fixed
seed: fictional patients, random values (each row abnormal with probability 0.3), 4 layouts,
several fonts, US and SI units (some with decimal commas), and scan-like degradations
(rotation, blur, noise, shading, downscaling, JPEG compression). The test split was never used for development or tuning. The external set is 14
public sample reports from a lab-software vendor and two laboratories (see
`eval/external/SOURCES.md`). They are not redistributed: the fetch script downloads them.

**Metrics** (rows matched to ground truth by test):

- *Field accuracy*: share of ground-truth rows whose test name / value / unit was read correctly
  (a missed row counts as wrong).
- *Abnormal sensitivity*: abnormal rows labelled with the correct direction (Low/High).
- *Abnormal flagged*: abnormal rows labelled Low, High or Check, i.e. not silently Normal.
- *False-reassurance rate*: abnormal rows labelled Normal.
- *Errors caught by Check*: rows read wrongly (or spurious) that were labelled Check.

**Ablation baseline**: the raw image goes straight to Tesseract (no preprocessing) and the
pipeline always outputs Low/Normal/High (no Check gating). Further single-component ablations
are in `eval/results.json`.

## Results

| Metric | Dev: full | Dev: baseline | **Test: full** | Test: baseline | External: full | External: baseline |
|---|---:|---:|---:|---:|---:|---:|
| Reports / rows (abnormal) | 50 / 459 (140) | | **100 / 866 (249)** | | 14 / 36 (18) | |
| Test name accuracy | 96.7% | 77.1% | **94.7%** | 76.0% | 83.3% | 83.3% |
| Value accuracy | 90.6% | 67.5% | **90.4%** | 66.6% | 77.8% | 75.0% |
| Unit accuracy | 90.2% | 63.4% | **87.5%** | 66.2% | 0.0% | 0.0% |
| All three fields correct | 87.6% | 59.9% | **85.9%** | 60.9% | 0.0% | 0.0% |
| Abnormal sensitivity (correct Low/High) | 75.0% | 56.4% | **77.9%** | 65.5% | 0.0% | 0.0% |
| Abnormal flagged (Low/High/Check) | 95.7% | 72.9% | **96.8%** | 79.1% | 72.2% | 72.2% |
| False-reassurance rate | 0.0% | 0.7% | **0.4%** | 0.4% | 0.0% | 0.0% |
| Errors caught by Check | 97.6% | 81.0% | **96.0%** | 64.7% | 100.0% | 100.0% |
| Check rate on correctly read rows | 10.4% | 0.0% | **10.2%** | 0.0% | n/a | n/a |

**What the numbers mean.**

- On the held-out synthetic test set, ClearLab read 85.9% of rows fully correctly and caught
  96.0% of its reading errors with Check (baseline: 64.7%). One abnormal value out of 249 was
  labelled Normal: an AST of 59 U/L (lab-flagged H) was read as 39 and the H flag was lost, so
  the misread value fell inside the range with nothing left to contradict it.
- **On the external set, ClearLab failed.** None of the 36 rows was read with its unit and every
  row ended as Check (or was missed), so it labelled no value Low or High. These real layouts print
  columns in an order the synthetic generator never produced (`value | Normal/High/Low word |
  range | unit`). The parser therefore dropped the trailing unit or took the flag word
  "Normal" as the unit. The safety net held: no abnormal value was labelled Normal. But the
  app is not yet useful on these layouts, and the synthetic numbers overstate real-world
  performance.
- In the external set, 11 printed rows for supported tests were left out of scoring because
  ClearLab does not support their printed unit (`K/mcL`, `M/mcL`, `gm%`, `mill/cumm`, `cumm`).
  The pipeline still output 5 of them (all as Check), and they count as "spurious" errors in
  the table. Eleven of the 14 external reports come from one vendor's templates (Drlogy).
- The decimal-shift guard (added on the dev split before the freeze) raised errors caught by
  Check on dev from 95.2% to 97.6%. It cost two true positives: very high liver enzymes (ALT
  206, GGT 263) became Check instead of High.

## Known limitations

- **Synthetic data.** Development and the main test set are synthetic. The external set shows
  that real report layouts (column order, flag words, units like `cumm` or `gm%`) break the
  parser, and that the synthetic results do not transfer.
- **Adults only.** Reference ranges are adult (18+) ranges. Pregnancy-specific ranges are not
  covered.
- **LDL threshold.** LDL is flagged High from 130 mg/dL (ABIM "borderline-high"), while many
  labs flag from 100 mg/dL ("optimal" < 100). When the lab's printed range is read, it is used
  instead.
- **Decimal loss.** A lost decimal point that lands the value inside or near the range
  cannot be detected. The 5x guard only catches large shifts: on dev, BUN 7.5 read as 75 (about
  3x the limit) was still labelled High.
- **Tesseract version differences.** Results were measured with Tesseract 5.4.0 (Windows). The
  live app runs the Debian package (5.3.x), and OCR output, and therefore the numbers, can
  differ slightly between versions.
- **One page.** Only the first page of a PDF is read.
- **English only**, 23 tests, and a fixed list of units per test.

## Attributions

- Reference ranges: [ABIM Laboratory Test Reference Ranges, January 2026](https://www.abim.org/Media/bfijryql/laboratory-reference-ranges.pdf),
  American Board of Internal Medicine (cited per row in `data/reference_ranges.csv`).
- OCR: [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) (Apache 2.0).
- Libraries: Streamlit, pytesseract, OpenCV, NumPy, Pillow, pypdfium2 (PDFium), RapidFuzz,
  pytest.
- Fonts in the app: [Inter](https://rsms.me/inter/) and [Space Grotesk](https://github.com/floriankarsten/space-grotesk)
  (SIL Open Font License), loaded from Google Fonts.
- Fonts used to render synthetic reports: DejaVu fonts (Bitstream Vera licence) and STIX fonts
  (SIL Open Font License); licence files in `eval/fonts/`.
- External sample reports: Drlogy, Flabs LIS and ARUP Laboratories (see
  `eval/external/SOURCES.md`); not redistributed.

UI designed with Claude Design; code written with Claude Code.
