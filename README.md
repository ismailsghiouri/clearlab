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
2. **Extract.** A rule-based parser finds the test name (fuzzy matching against the supported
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
   place (unless the lab's printed H/L flag or range confirms the reading); a lab H/L flag
   that disagrees with the computed status; (v2.1) one uncertain digit inside an otherwise
   confident value; (v2.1) a value exactly on a printed range limit with no flag to settle it.

Supported tests (compared with a range): hemoglobin, hematocrit, red and white blood cells,
platelets, MCV, ferritin, iron, glucose, HbA1c, total/LDL/HDL cholesterol, triglycerides,
creatinine, BUN, urea, ALT, AST, GGT, total bilirubin, TSH and free T4; added in v2.1: sodium,
potassium, chloride, calcium, magnesium, CRP, hs-CRP, vitamin D (25-OH), vitamin B12 and folate.

Recognized but always **Check** (v2.1): estradiol, LH, FSH, progesterone and prolactin, whose
normal range depends on the menstrual cycle phase, pregnancy or menopause; and a CRP whose
report does not say whether it is standard or high-sensitivity CRP.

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
python -m pytest                                      # unit tests
python -m eval.generate --check                       # v1 synthetic reports (fixed seed)
python -m eval.generate --set v2 --check              # v2 synthetic layouts (own seed)
python -m eval.generate --set v21 --check             # v2.1 reports with the new tests (own seed)
python -m eval.external.fetch                         # download external-dev samples
python -m eval.external.fetch --set test              # download external-test samples

python -m eval.evaluate                               # dev split, all configurations
python -m eval.evaluate --split dev2                  # v2-layout dev split
python -m eval.evaluate --split dev21                 # v2.1 dev split
python -m eval.evaluate --split external-dev          # samples seen during v2 development

python -m eval.evaluate --split test21 --final        # held out: run once, for the final numbers
python -m eval.evaluate --split test --final
python -m eval.evaluate --split test2 --final
python -m eval.evaluate --split external-test --final

python -m eval.evaluate --ci-table                    # all saved results with 95% intervals
```

The evaluation script at `main` is the v2.1 one: results go to `eval/results/v21/<split>.json`
and are merged into `eval/results_v21.json` (with the git commit and Tesseract version). The
v2.1 numbers below come from a **single run at the git tag `eval-freeze-v2.1`**. The v2 numbers
are kept unchanged from the tag `eval-freeze-v2` (`eval/results_v2.json`, `eval/results/v2/`),
and the v1 numbers from the tag `eval-freeze` (`eval/results.json`). No tuning was done after
any of the tags. To reproduce v1 or v2 exactly, check out its tag.

**Data.** All synthetic data is generated with fixed seeds; patients are fictional.

| Split | What | Used for |
|---|---|---|
| dev / test | 50 / 100 synthetic reports, 4 layouts (v1 generator) | dev: v1 and v2 development. test: held out |
| dev2 / test2 | 50 / 100 synthetic reports, 4 new layouts copying real column orders and units (v2) | dev2: v2 development. test2: held out |
| dev21 / test21 | 50 / 100 synthetic reports with the v2.1 tests, all 8 layouts, 48% tilted phone photos (v2.1, own seed) | dev21: v2.1 development. test21: held out |
| external-dev | 14 public sample reports (Drlogy, Flabs, ARUP) | v1: held out. **v2: seen during development** |
| external-test | 20 public sample reports from 5 new publishers (CoreLab LIS, Access Medical Laboratories, MyPathologic, AMPATH, Cliniqa) | held out, labelled before the pipeline ran on them |

Synthetic reports use random values (each row abnormal with probability 0.3), several fonts,
US and SI units (some with decimal commas) and scan-like degradations (rotation, blur, noise,
shading, downscaling, JPEG). The public samples are not redistributed: the fetch script
downloads them (sources and licences in `eval/external/SOURCES.md` and
`eval/external_test/SOURCES.md`). Their labels were written by hand from each PDF's text layer;
a document was rejected if its patient looked real (rule in `eval/external/README.md`).

**Metrics** (rows matched to ground truth by test):

- *Field accuracy*: share of ground-truth rows whose test name / value / unit was read correctly
  (a missed row counts as wrong).
- *Abnormal sensitivity*: abnormal rows labelled with the correct direction (Low/High).
- *Abnormal flagged*: abnormal rows labelled Low, High or Check, i.e. not silently Normal.
- *False-reassurance rate*: abnormal rows labelled Normal.
- *Errors caught by Check*: rows that were output but read wrongly (or spurious) and labelled
  Check. Rows that were missed entirely are not in this denominator; they lower field accuracy.

Every proportion is shown as **rate (k/n) [95% Wilson interval]**.

**Ablation baseline**: the raw image goes straight to Tesseract (no preprocessing) and the
pipeline always outputs Low/Normal/High (no Check gating). Further single-component ablations
are in `eval/results_v2.json` and `eval/results_v21.json`.

v2.1 adds two metrics: *Needless Check* (correctly read rows marked Check, excluding rows that
must be Check whatever their value) and *Required Check honored* (sex hormones and CRP of
unclear type that were marked Check). On the splits made before v2.1, only the 23 v2 tests are
labelled, so rows for the new tests are not scored there.

## Results

The v2.1 results come first; the v2 results and the v1/v2 comparison follow unchanged.

### v2.1 additions (held out, one run at `eval-freeze-v2.1`)

v2.1 adds 10 tests compared with a range (sodium, potassium, chloride, calcium, magnesium, CRP,
hs-CRP, vitamin D, vitamin B12, folate) and 5 sex hormones that are recognized but always marked
Check. It also adds two Check rules: one uncertain digit inside an otherwise confident value
(Tesseract's per-character confidences and LSTM alternatives), and a value exactly on a printed
range limit with no flag to settle it. A flag printed in italics or blurred can now be read
from the OCR's alternative characters. The new ranges are ABIM (January 2026), cited per row in
`data/reference_ranges.csv`. Tuning was done on dev21 (and checked on dev, dev2 and
external-dev, which were required not to get worse), never on a held-out split.

**The new tests are evaluated on synthetic data only.** None of the real sample sets labels
them, so there is no real-report evidence for v2.1's new tests yet.

**Merge rule, set before the run:** v2.1 replaces v2 on `main` only if false reassurance on
every held-out set is not worse than v2 and is at most 1% on test21. Both conditions held
(point estimates), so v2.1 is the live version.

**Synthetic test21 split** (100 reports, 803 rows, 146 abnormal; 48 of the 100 reports are tilted
phone photos, 33 have italic flags)

| Metric | Full pipeline | Baseline |
|---|---:|---:|
| Test name accuracy | 83.9% (674/803) [81.2–86.3] | 78.6% (631/803) [75.6–81.3] |
| Value accuracy | 75.7% (608/803) [72.6–78.5] | 62.5% (502/803) [59.1–65.8] |
| Unit accuracy | 73.0% (586/803) [69.8–75.9] | 58.4% (469/803) [55.0–61.8] |
| All three fields correct | **68.0% (546/803) [64.7–71.1]** | 48.7% (391/803) [45.2–52.1] |
| Abnormal sensitivity (correct Low/High) | 63.7% (93/146) [55.6–71.0] | 56.9% (83/146) [48.7–64.6] |
| Abnormal flagged (Low/High/Check) | 87.0% (127/146) [80.6–91.5] | 81.5% (119/146) [74.4–87.0] |
| False-reassurance rate | **0.0% (0/146) [0.0–2.6]** | 0.7% (1/146) [0.1–3.8] |
| Errors caught by Check | **99.2% (128/129) [95.7–99.9]** | 79.3% (195/246) [73.8–83.9] |
| Needless Check | 9.6% (37/387) [7.0–12.9] | 0.7% (2/288) [0.2–2.5] |
| Required Check honored (sex hormones, unclear CRP) | 79.8% (201/252) [74.4–84.3] | 77.4% (195/252) [71.8–82.1] |

What these numbers mean:

- **No false reassurance, but the interval is wide.** 0 of 146 abnormal rows were labelled
  Normal; with 95% confidence the true rate is at most 2.6%, so the data cannot show that it is
  below the 1% target, only that the point estimate is.
- **Missed rows are the main weakness.** The full pipeline output no row at all for 16.1%
  (129/803) [13.7–18.8] of the printed tests, including 19 of the 146 abnormal rows (13.0%
  [8.5–19.4]) and all 51 required-Check rows that were not honored. A missed row is not
  reassurance (the user sees no result for that test), but it is not a warning either. Every
  required-Check row that was output was marked Check.
- **Tilted phone photos are much harder.** All three fields correct: 49.4% (206/417)
  [44.6–54.2] on the photo reports vs 88.1% (340/386) [84.5–91.0] on flat scans; 112 of the
  129 missed rows were on photos.
- **Check costs more here.** 35.9% of correctly read rows were marked Check, but most of these
  are sex hormones that are always Check by design; excluding them, 9.6% were needless.

**v2 vs v2.1 on the v2 held-out sets** (full pipeline; the v2.1 tests are not scored here)

| | v2 (`eval-freeze-v2`) | v2.1 (`eval-freeze-v2.1`) |
|---|---:|---:|
| **Synthetic test**: all three fields correct | 87.0% (753/866) [84.5–89.0] | 87.0% (753/866) [84.5–89.0] |
| Synthetic test: abnormal sensitivity | 79.9% (199/249) [74.5–84.4] | 79.9% (199/249) [74.5–84.4] |
| Synthetic test: false reassurance | 0.4% (1/249) [0.1–2.2] | 0.4% (1/249) [0.1–2.2] |
| Synthetic test: Check on correctly read rows | 8.5% (64/753) [6.7–10.7] | 8.6% (65/753) [6.8–10.8] |
| **Synthetic test2**: all three fields correct | 88.0% (813/924) [85.7–89.9] | 88.0% (813/924) [85.7–89.9] |
| Synthetic test2: abnormal sensitivity | 77.5% (217/280) [72.3–82.0] | 77.5% (217/280) [72.3–82.0] |
| Synthetic test2: false reassurance | 0.0% (0/280) [0.0–1.4] | 0.0% (0/280) [0.0–1.4] |
| Synthetic test2: Check on correctly read rows | 6.0% (49/813) [4.6–7.9] | 6.3% (51/813) [4.8–8.2] |
| **External-test** (20 real samples): all three fields correct | 72.7% (80/110) [63.7–80.2] | 72.7% (80/110) [63.7–80.2] |
| External-test: abnormal sensitivity | 100.0% (9/9) [70.1–100.0] | 100.0% (9/9) [70.1–100.0] |
| External-test: false reassurance | 0.0% (0/9) [0.0–29.9] | 0.0% (0/9) [0.0–29.9] |
| External-test: Check on correctly read rows | 0.0% (0/80) [0.0–4.6] | 1.2% (1/80) [0.2–6.8] |

On the v2 tests, v2.1 reads exactly the same values as v2. The only differences are 4 rows,
read correctly and Normal in v2, that v2.1 now marks Check: two values exactly on a printed range
limit (an HbA1c of 4.0 on test, a BUN of 20 on external-test) and two values with one uncertain
digit (bilirubin and TSH on test2). No abnormal row changed status. The CoreLab problem found
in v2 (preprocessing hurts ruled-grid PDFs) was not addressed in v2.1.

### v2 final results (held out, one run at `eval-freeze-v2`)

**Synthetic test split** (100 reports, 866 rows, 249 abnormal)

| Metric | Full pipeline | Baseline |
|---|---:|---:|
| Test name accuracy | 96.1% (832/866) [94.6–97.2] | 81.9% (709/866) [79.2–84.3] |
| Value accuracy | 90.9% (787/866) [88.8–92.6] | 68.8% (596/866) [65.7–71.8] |
| Unit accuracy | 89.6% (776/866) [87.4–91.5] | 72.5% (628/866) [69.5–75.4] |
| All three fields correct | **87.0% (753/866) [84.5–89.0]** | 63.4% (549/866) [60.1–66.5] |
| Abnormal sensitivity (correct Low/High) | 79.9% (199/249) [74.5–84.4] | 69.1% (172/249) [63.1–74.5] |
| Abnormal flagged (Low/High/Check) | 96.8% (241/249) [93.8–98.4] | 81.9% (204/249) [76.7–86.2] |
| False-reassurance rate | **0.4% (1/249) [0.1–2.2]** | 1.2% (3/249) [0.4–3.5] |
| Errors caught by Check | **96.2% (76/79) [89.4–98.7]** | 48.4% (78/161) [40.8–56.1] |
| Check rate on correctly read rows | 8.5% (64/753) [6.7–10.7] | 0.0% (0/549) [0.0–0.7] |

**Synthetic test2 split, v2 layouts** (100 reports, 924 rows, 280 abnormal)

| Metric | Full pipeline | Baseline |
|---|---:|---:|
| Test name accuracy | 98.3% (908/924) [97.2–98.9] | 86.7% (801/924) [84.4–88.7] |
| Value accuracy | 95.2% (880/924) [93.7–96.4] | 70.7% (653/924) [67.7–73.5] |
| Unit accuracy | 90.6% (837/924) [88.5–92.3] | 65.0% (601/924) [61.9–68.0] |
| All three fields correct | **88.0% (813/924) [85.7–89.9]** | 55.7% (515/924) [52.5–58.9] |
| Abnormal sensitivity (correct Low/High) | 77.5% (217/280) [72.3–82.0] | 62.1% (174/280) [56.3–67.6] |
| Abnormal flagged (Low/High/Check) | 98.2% (275/280) [95.9–99.2] | 85.4% (239/280) [80.7–89.0] |
| False-reassurance rate | **0.0% (0/280) [0.0–1.4]** | 1.1% (3/280) [0.4–3.1] |
| Errors caught by Check | **95.8% (91/95) [89.7–98.4]** | 69.4% (200/288) [63.9–74.5] |
| Check rate on correctly read rows | 6.0% (49/813) [4.6–7.9] | 0.0% (0/515) [0.0–0.7] |

**External-test: 20 fresh public sample reports** (110 rows, **only 9 abnormal**)

| Metric | Full pipeline | Baseline |
|---|---:|---:|
| Test name accuracy | 80.9% (89/110) [72.6–87.2] | 99.1% (109/110) [95.0–99.8] |
| Value accuracy | 78.2% (86/110) [69.6–84.9] | 94.5% (104/110) [88.6–97.5] |
| Unit accuracy | 74.6% (82/110) [65.7–81.8] | 91.8% (101/110) [85.2–95.6] |
| All three fields correct | **72.7% (80/110) [63.7–80.2]** | 87.3% (96/110) [79.8–92.3] |
| Abnormal sensitivity (correct Low/High) | 100.0% (9/9) [70.1–100.0] | 100.0% (9/9) [70.1–100.0] |
| Abnormal flagged (Low/High/Check) | 100.0% (9/9) [70.1–100.0] | 100.0% (9/9) [70.1–100.0] |
| False-reassurance rate | **0.0% (0/9) [0.0–29.9]** | 0.0% (0/9) [0.0–29.9] |
| Errors caught by Check | 88.9% (8/9) [56.5–98.0] | 66.7% (10/15) [41.7–84.8] |
| Check rate on correctly read rows | 0.0% (0/80) [0.0–4.6] | 0.0% (0/96) [0.0–3.9] |

**External-test sensitivity is based on few abnormal rows.** Only 9 of the 110 rows are
abnormal (6 from Access Medical Laboratories, 2 from Cliniqa, 1 from MyPathologic; none from
CoreLab or AMPATH). "100% sensitivity, 0% false reassurance" here only supports, with 95% confidence, a
sensitivity of at least 70.1% and a false-reassurance rate of at most 29.9%. It is not evidence that
ClearLab never misses an abnormal value on real reports.

### v1 and v2 side by side (full pipeline)

| | v1 (`eval-freeze`) | v2 (`eval-freeze-v2`) |
|---|---:|---:|
| **Synthetic test**: all three fields correct | 85.9% (744/866) [83.4–88.1] | 87.0% (753/866) [84.5–89.0] |
| Synthetic test: abnormal sensitivity | 77.9% (194/249) [72.4–82.6] | 79.9% (199/249) [74.5–84.4] |
| Synthetic test: false reassurance | 0.4% (1/249) [0.1–2.2] | 0.4% (1/249) [0.1–2.2] |
| Synthetic test: errors caught by Check | 96.0% (73/76) [89.0–98.7] | 96.2% (76/79) [89.4–98.7] |
| **Real samples, held out** (v1: 14 reports; v2: 20 new reports): all three fields correct | 0.0% (0/36) [0.0–9.6] | 72.7% (80/110) [63.7–80.2] |
| Real samples, held out: abnormal sensitivity | 0.0% (0/18) [0.0–17.6] | 100.0% (9/9) [70.1–100.0] |
| Real samples, held out: false reassurance | 0.0% (0/18) [0.0–17.6] | 0.0% (0/9) [0.0–29.9] |
| v1's 14 real samples, all three fields correct | 0.0% (0/36) [0.0–9.6] | 97.9% (46/47) [88.9–99.6], *seen during development* |

The two "real samples, held out" rows are different report sets (v2 could not be tested on
v1's set once it had been used for development), so they are not a like-for-like comparison.

**What failed in v1.** On real sample reports, v1 read no row correctly. Real labs print
columns in orders the v1 synthetic generator never produced (`value | Normal/High/Low word |
range | unit`). The v1 parser assumed a fixed column order, so it dropped the trailing unit or
took the flag word "Normal" as the unit. Every row ended as Check or was missed; the safety
net held (no false reassurance), but the app was not useful on those layouts. v1 also rejected
common units such as `K/mcL`, `gm%` and `cumm`, and its decimal-shift guard turned true
high liver enzymes (ALT 206, GGT 263) into Check.

**What changed in v2.**

1. The 14 v1 external reports became development data ("external-dev").
2. The parser is layout-agnostic: it classifies each token on a line (test name, number, flag
   word, range, unit) instead of relying on column order, and handles a test name printed on
   its own line above its values.
3. More unit spellings (`K/mcL`, `gm%`, `mill/cumm`, `cumm`, `lakhs/cumm`, `x10E3/uL`, `mcg/dL`).
4. Four new synthetic layouts that copy real column orders and units (dev2/test2, own seed;
   the v1 synthetic data is unchanged).
5. The decimal-shift guard no longer fires when the lab's printed H/L flag or range agrees
   with the reading (ALT 206 is now High; GGT 263 with no printed flag stays Check).
6. Tuning on dev, dev2 and external-dev only; then a fresh external-test set, labelled before
   the first run, and one final run.

**What the v2 numbers mean.**

- **Synthetic data:** v2 is at least as good as v1 on the unchanged test split and reaches
  88.0% fully correct rows on the new layouts. The one false reassurance on the test split is
  the same as in v1: an AST of 59 U/L (lab-flagged H) read as 39 with the H flag lost.
- **Real reports: much better than v1, but the full pipeline lost to the baseline.** On the
  fresh external-test set, the full pipeline read 72.7% of rows fully correctly; the baseline
  without image preprocessing read 87.3%. Most of the gap is one publisher: on CoreLab's
  reports, the full pipeline missed 19 of 24 rows, while the baseline read 23 of 24. These
  reports are clean PDF renders with every cell boxed by ruled lines. The preprocessing (built
  for scan-like photos) is the likely cause, since the raw image reads fine; this was found
  after the freeze and was not fixed, so these numbers stay as measured.

  | Rows fully correct (full / baseline) | CoreLab | Access Labs | MyPathologic | AMPATH | Cliniqa |
  |---|---:|---:|---:|---:|---:|
  | Full pipeline | 5/24 | 59/63 | 1/3 | 13/15 | 2/5 |
  | Baseline | 23/24 | 55/63 | 3/3 | 13/15 | 2/5 |

- **Check still matters.** Without Check gating, the baseline turned misreads into confident
  results: TSH 2.4 read as 24 (High) and an RBC of 4.6 read as 46 (High), both false alarms.
  The full pipeline marked 8 of its 9 misreads Check.
- **One silent error.** On one AMPATH lipid report, both configurations took the VLDL value
  printed below the LDL row (22.4) as LDL (true value 76.6) and labelled it Normal without a
  Check. The true value was normal too, so the status was right by luck.
- **Excluded rows.** On external-test, 2 rows were left out of scoring by the labelling rules:
  CoreLab's platelet counts, printed in `lakhs/μL`, a unit ClearLab does not accept (2
  reports). No rows were excluded for Access Labs, MyPathologic, AMPATH or Cliniqa. In v1,
  external-dev had 11 rows excluded for unaccepted units (Drlogy: 6 `cumm`, 3 `mill/cumm`;
  Flabs: 1 `gm%`, 1 `Million/cumm`); v2 accepts these units, so all 47 rows are now scored.
  Rows for tests ClearLab does not support (e.g. total T3/T4, MCH, sodium) are never labelled.

<details>
<summary>All splits with 95% intervals (v1 frozen, v2 and v2.1 development splits)</summary>

Generated by `python -m eval.evaluate --ci-table`. v1 test and v1 external were held out at
`eval-freeze`; dev, dev2, dev21 and (for v2 and v2.1) external-dev were used for tuning, so their numbers are
optimistic.

#### v1 (eval-freeze): dev

| Metric | full | baseline |
|---|---:|---:|
| Test name accuracy | 96.7% (444/459) [94.7–98.0] | 77.1% (354/459) [73.1–80.7] |
| Value accuracy | 90.6% (416/459) [87.6–93.0] | 67.5% (310/459) [63.1–71.7] |
| Unit accuracy | 90.2% (414/459) [87.1–92.6] | 63.4% (291/459) [58.9–67.7] |
| All three fields correct | 87.6% (402/459) [84.2–90.3] | 59.9% (275/459) [55.4–64.3] |
| Abnormal sensitivity (correct Low/High) | 75.0% (105/140) [67.2–81.4] | 56.4% (79/140) [48.1–64.4] |
| Abnormal flagged (Low/High/Check) | 95.7% (134/140) [91.0–98.0] | 72.9% (102/140) [65.0–79.5] |
| False-reassurance rate (abnormal -> Normal) | 0.0% (0/140) [0.0–2.7] | 0.7% (1/140) [0.1–3.9] |
| Normal rows labelled Normal | 79.9% (255/319) [75.2–84.0] | 63.9% (204/319) [58.5–69.0] |
| Errors caught by Check | 97.6% (41/42) [87.7–99.6] | 81.0% (64/79) [71.0–88.1] |
| Check rate on correctly read rows | 10.4% (42/402) [7.8–13.8] | 0.0% (0/275) [0.0–1.4] |

50 reports, 459 result rows, 140 abnormal. Cells: rate (k/n) [95% Wilson interval].

#### v1 (eval-freeze): test

| Metric | full | baseline |
|---|---:|---:|
| Test name accuracy | 94.7% (820/866) [93.0–96.0] | 76.0% (658/866) [73.0–78.7] |
| Value accuracy | 90.4% (783/866) [88.3–92.2] | 66.6% (577/866) [63.4–69.7] |
| Unit accuracy | 87.5% (758/866) [85.2–89.6] | 66.2% (573/866) [62.9–69.2] |
| All three fields correct | 85.9% (744/866) [83.4–88.1] | 60.9% (527/866) [57.6–64.0] |
| Abnormal sensitivity (correct Low/High) | 77.9% (194/249) [72.4–82.6] | 65.5% (163/249) [59.4–71.1] |
| Abnormal flagged (Low/High/Check) | 96.8% (241/249) [93.8–98.4] | 79.1% (197/249) [73.6–83.7] |
| False-reassurance rate (abnormal -> Normal) | 0.4% (1/249) [0.1–2.2] | 0.4% (1/249) [0.1–2.2] |
| Normal rows labelled Normal | 77.0% (475/617) [73.5–80.1] | 60.1% (371/617) [56.2–63.9] |
| Errors caught by Check | 96.0% (73/76) [89.0–98.7] | 64.7% (86/133) [56.2–72.3] |
| Check rate on correctly read rows | 10.2% (76/744) [8.2–12.6] | 0.0% (0/527) [0.0–0.7] |

100 reports, 866 result rows, 249 abnormal. Cells: rate (k/n) [95% Wilson interval].

#### v1 (eval-freeze): external

| Metric | full | baseline |
|---|---:|---:|
| Test name accuracy | 83.3% (30/36) [68.1–92.1] | 83.3% (30/36) [68.1–92.1] |
| Value accuracy | 77.8% (28/36) [61.9–88.3] | 75.0% (27/36) [58.9–86.2] |
| Unit accuracy | 0.0% (0/36) [0.0–9.6] | 0.0% (0/36) [0.0–9.6] |
| All three fields correct | 0.0% (0/36) [0.0–9.6] | 0.0% (0/36) [0.0–9.6] |
| Abnormal sensitivity (correct Low/High) | 0.0% (0/18) [0.0–17.6] | 0.0% (0/18) [0.0–17.6] |
| Abnormal flagged (Low/High/Check) | 72.2% (13/18) [49.1–87.5] | 72.2% (13/18) [49.1–87.5] |
| False-reassurance rate (abnormal -> Normal) | 0.0% (0/18) [0.0–17.6] | 0.0% (0/18) [0.0–17.6] |
| Normal rows labelled Normal | 0.0% (0/18) [0.0–17.6] | 0.0% (0/18) [0.0–17.6] |
| Errors caught by Check | 100.0% (36/36) [90.4–100.0] | 100.0% (35/35) [90.1–100.0] |
| Check rate on correctly read rows | n/a | n/a |

14 reports, 36 result rows, 18 abnormal. Cells: rate (k/n) [95% Wilson interval].

#### v2: dev

| Metric | full | baseline |
|---|---:|---:|
| Test name accuracy | 97.8% (449/459) [96.0–98.8] | 81.9% (376/459) [78.1–85.2] |
| Value accuracy | 91.9% (422/459) [89.1–94.1] | 70.2% (322/459) [65.8–74.2] |
| Unit accuracy | 92.6% (425/459) [89.8–94.7] | 70.6% (324/459) [66.3–74.6] |
| All three fields correct | 89.3% (410/459) [86.2–91.8] | 63.8% (293/459) [59.3–68.1] |
| Abnormal sensitivity (correct Low/High) | 77.9% (109/140) [70.3–83.9] | 65.0% (91/140) [56.8–72.4] |
| Abnormal flagged (Low/High/Check) | 97.1% (136/140) [92.9–98.9] | 75.7% (106/140) [68.0–82.1] |
| False-reassurance rate (abnormal -> Normal) | 0.0% (0/140) [0.0–2.7] | 1.4% (2/140) [0.4–5.1] |
| Normal rows labelled Normal | 82.1% (262/319) [77.5–86.0] | 68.7% (219/319) [63.4–73.5] |
| Errors caught by Check | 97.4% (38/39) [86.8–99.6] | 60.2% (50/83) [49.5–70.1] |
| Check rate on correctly read rows | 9.5% (39/410) [7.0–12.7] | 0.0% (0/293) [0.0–1.3] |

50 reports, 459 result rows, 140 abnormal. Cells: rate (k/n) [95% Wilson interval].

#### v2: dev2

| Metric | full | baseline |
|---|---:|---:|
| Test name accuracy | 98.3% (404/411) [96.5–99.2] | 87.1% (358/411) [83.5–90.0] |
| Value accuracy | 96.8% (398/411) [94.7–98.1] | 72.5% (298/411) [68.0–76.6] |
| Unit accuracy | 91.5% (376/411) [88.4–93.8] | 67.6% (278/411) [63.0–72.0] |
| All three fields correct | 90.8% (373/411) [87.6–93.2] | 58.1% (239/411) [53.3–62.8] |
| Abnormal sensitivity (correct Low/High) | 81.1% (120/148) [74.0–86.6] | 62.8% (93/148) [54.8–70.2] |
| Abnormal flagged (Low/High/Check) | 98.0% (145/148) [94.2–99.3] | 87.8% (130/148) [81.6–92.2] |
| False-reassurance rate (abnormal -> Normal) | 0.7% (1/148) [0.1–3.7] | 0.7% (1/148) [0.1–3.7] |
| Normal rows labelled Normal | 86.3% (227/263) [81.6–90.0] | 61.6% (162/263) [55.6–67.3] |
| Errors caught by Check | 96.8% (30/31) [83.8–99.4] | 65.5% (78/119) [56.6–73.5] |
| Check rate on correctly read rows | 7.0% (26/373) [4.8–10.0] | 0.0% (0/239) [0.0–1.6] |

50 reports, 411 result rows, 148 abnormal. Cells: rate (k/n) [95% Wilson interval].

#### v2: external-dev

| Metric | full | baseline |
|---|---:|---:|
| Test name accuracy | 100.0% (47/47) [92.4–100.0] | 95.7% (45/47) [85.8–98.8] |
| Value accuracy | 100.0% (47/47) [92.4–100.0] | 93.6% (44/47) [82.8–97.8] |
| Unit accuracy | 97.9% (46/47) [88.9–99.6] | 93.6% (44/47) [82.8–97.8] |
| All three fields correct | 97.9% (46/47) [88.9–99.6] | 91.5% (43/47) [80.1–96.6] |
| Abnormal sensitivity (correct Low/High) | 77.3% (17/22) [56.6–89.9] | 90.9% (20/22) [72.2–97.5] |
| Abnormal flagged (Low/High/Check) | 100.0% (22/22) [85.1–100.0] | 95.5% (21/22) [78.2–99.2] |
| False-reassurance rate (abnormal -> Normal) | 0.0% (0/22) [0.0–14.9] | 0.0% (0/22) [0.0–14.9] |
| Normal rows labelled Normal | 100.0% (25/25) [86.7–100.0] | 92.0% (23/25) [75.0–97.8] |
| Errors caught by Check | 100.0% (1/1) [20.6–100.0] | 50.0% (1/2) [9.4–90.5] |
| Check rate on correctly read rows | 8.7% (4/46) [3.4–20.3] | 0.0% (0/43) [0.0–8.2] |

14 reports, 47 result rows, 22 abnormal. Cells: rate (k/n) [95% Wilson interval].

#### v2.1: dev21

| Metric | full | baseline |
|---|---:|---:|
| Test name accuracy | 90.5% (381/421) [87.3–92.9] | 78.6% (331/421) [74.5–82.3] |
| Value accuracy | 85.5% (360/421) [81.8–88.5] | 62.0% (261/421) [57.3–66.5] |
| Unit accuracy | 78.9% (332/421) [74.7–82.5] | 62.5% (263/421) [57.8–67.0] |
| All three fields correct | 75.5% (318/421) [71.2–79.4] | 52.5% (221/421) [47.7–57.2] |
| Abnormal sensitivity (correct Low/High) | 75.5% (71/94) [66.0–83.1] | 61.7% (58/94) [51.6–70.9] |
| Abnormal flagged (Low/High/Check) | 92.5% (87/94) [85.4–96.4] | 77.7% (73/94) [68.2–84.9] |
| False-reassurance rate (abnormal -> Normal) | 0.0% (0/94) [0.0–3.9] | 3.2% (3/94) [1.1–9.0] |
| Normal rows labelled Normal | 72.3% (141/195) [65.6–78.1] | 55.9% (109/195) [48.9–62.7] |
| Errors caught by Check | 100.0% (63/63) [94.2–100.0] | 64.0% (71/111) [54.7–72.3] |
| Check rate on correctly read rows | 33.0% (105/318) [28.1–38.4] | 29.4% (65/221) [23.8–35.7] |
| Needless Check (correct rows, excluding required Check) | 6.6% (15/228) [4.0–10.6] | 0.6% (1/157) [0.1–3.5] |
| Required Check honored (sex hormones, unclear CRP) | 87.1% (115/132) [80.3–91.8] | 76.5% (101/132) [68.6–82.9] |

50 reports, 421 result rows, 94 abnormal. Cells: rate (k/n) [95% Wilson interval].

The v2.1 results on dev, dev2 and external-dev (all configurations) are in `eval/results_v21.json`.
Full pipeline, v2 to v2.1: all-fields accuracy is unchanged on all three; Check on correctly read
rows rose slightly on dev (9.5% to 10.0%) and dev2 (7.0% to 7.2%); the dev2 false reassurance below
(v2) became a Check in v2.1 (dev2 false reassurance 1/148 to 0/148).

The dev2 false reassurance is an HbA1c of 20 mmol/mol, just below the lower limit: the
generator prints that range rounded to "20 – 38" and OCR lost the `L*` flag.

</details>

## Known limitations

- **Real-report coverage is thin.** The held-out real set has 20 reports from 5 publishers and
  only 9 abnormal rows; the synthetic sets are much larger but synthetic.
- **Preprocessing can hurt clean digital reports.** On CoreLab's ruled-grid PDF reports the
  full pipeline missed most rows that the raw image reads correctly (found after the freeze,
  not fixed).
- **Rows close together.** A value printed on a neighbouring line can be taken for the test
  (VLDL read as LDL on one report) without a Check.
- **Missed rows (v2.1).** On test21, 16% of printed tests produced no row at all (13% of the
  abnormal ones); 112 of the 129 missed rows were on tilted phone photos. The user sees no
  result for those tests.
- **New tests are validated on synthetic data only (v2.1).** Sodium, potassium, chloride,
  calcium, magnesium, CRP, hs-CRP, vitamin D, B12 and folate have no real-report evaluation yet.
- **Sex hormones are never interpreted.** Estradiol, LH, FSH, progesterone and prolactin are
  always Check, because their range depends on the cycle phase, pregnancy or menopause.
- **Tilted phone photos (manual test on the live app, after the v2 freeze).** On a fictional,
  synthetic phone photo of a report taken at an angle (age 34, female), three problems showed up.
  The v2 pipeline and its results were not changed for this; v2.1 targets the first and third
  (per-digit confidence, italic flags from OCR alternatives) and adds tilted photos to the
  synthetic data. That photo was not used to tune v2.1 and was not re-scored.
  - WBC printed 11.6 was read as 21.6 and shown "Read with confidence". The status (High) was
    right by luck; the value was wrong and no Check was raised. Tesseract gives one confidence per
    word, so a single misread digit inside a word it is otherwise sure of does not lower that score.
  - Hematocrit printed 33.1 was read as 33.2. A one-digit error this small cannot be detected,
    and the status was not affected.
  - Hemoglobin 10.8 L and Hematocrit L were shown as Check because the italic, tilted "L" flag
    was misread. This is the safe outcome, but a correct reading was not confirmed.
- **Adults only.** Reference ranges are adult (18+) ranges. Pregnancy-specific ranges are not
  covered.
- **LDL threshold.** LDL is flagged High from 130 mg/dL (ABIM "borderline-high"), while many
  labs flag from 100 mg/dL ("optimal" < 100). When the lab's printed range is read, it is used
  instead.
- **Decimal loss.** A lost decimal point that lands the value inside or near the range
  cannot be detected. The 5x guard only catches large shifts, and it is skipped when the lab's
  printed flag or range confirms the reading.
- **Tesseract version differences.** Results were measured with Tesseract 5.4.0 (Windows). The
  live app runs the Debian package (5.3.x), and OCR output, and therefore the numbers, can
  differ slightly between versions.
- **One page.** Only the first page of a PDF is read.
- **English only**, 33 tests compared with a range (plus 5 always-Check hormones), and a fixed list of units per test (e.g. `lakhs/μL` is not
  accepted).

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
- External sample reports: Drlogy, Flabs LIS and ARUP Laboratories (external-dev, see
  `eval/external/SOURCES.md`); CoreLab LIS, Access Medical Laboratories, MyPathologic, AMPATH
  and Cliniqa (external-test, see `eval/external_test/SOURCES.md`). Not redistributed.

UI designed with Claude Design; code written with Claude Code.
