# External test set (held out)

20 public sample lab reports from 5 publishers, **none of them used before** (not in
`eval/external/`, not seen while developing v1 or v2). This is the held-out real-layout
test for v2.

Rules (the same as `eval/external/README.md`, including the patient/staff name rule):

- Only samples published by a laboratory or lab-software vendor, with placeholder patients.
  Every candidate was checked; rejected ones are listed in `SOURCES.md` with the reason.
- The PDFs are not redistributed: `python -m eval.external.fetch --set test` downloads each
  one, checks its SHA-256 against the label, and renders page 1 to
  `reports/xt_NN.local.png` (git-ignored).
- **Ground truth was written before the pipeline ever ran on these reports**, by hand from
  each PDF's text layer and checked against the rendered page. The labels were committed
  before the tag `eval-freeze-v2`; the pipeline code was not changed after the documents
  were first opened.
- Rows for tests ClearLab does not support (e.g. total T3/T4, MCH, sodium) are not labelled.
  Rows for supported tests whose printed unit ClearLab does not accept are listed in each
  label's `excluded_rows` and not scored.

## Contents

| Publisher | Reports | Scored rows | Abnormal | Excluded rows |
|---|---:|---:|---:|---|
| CoreLab LIS | 7 | 24 | 0 | 2 platelet rows printed in `lakhs/μL` (unit not accepted) |
| Access Medical Laboratories | 7 | 63 | 6 | 0 |
| MyPathologic | 1 | 3 | 1 | 0 |
| AMPATH | 4 | 15 | 0 | 0 |
| Cliniqa | 1 | 5 | 2 | 0 |
| **Total** | **20** | **110** | **9** | **2** |

Only 9 rows are abnormal, so abnormal sensitivity and the false-reassurance rate on this set
rest on few rows; read them with their 95% intervals (main README).

## Reproduce (final run only)

```
python -m eval.external.fetch --set test
python -m eval.evaluate --split external-test --final
```
