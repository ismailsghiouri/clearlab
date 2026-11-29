# External sample reports

This folder holds a small set (10–15) of **publicly available sample lab reports**, each with
hand-labelled ground truth. It checks whether the pipeline, developed on our synthetic
reports, also works on layouts and fonts that real laboratories use.

It is kept separate from the synthetic data in `eval/data/`:

- the synthetic generator never reads this folder;
- these reports are never used to develop or tune the pipeline (same rule as the synthetic
  test split): add them, label them, run the evaluation, report the numbers.

## What is allowed here

Only **specimen / sample reports that a laboratory, textbook or software vendor has published
as examples**, with fictional or placeholder patients (for example "John Doe", "Sample
Patient"). The repository is public and must contain **no real patient data**:

- never add a report from a real person, even with the name blacked out;
- if a sample shows anything that looks like a real person's details, do not use it;
- keep only files whose licence or terms allow redistribution. If a file cannot be
  redistributed, keep it out of git (see "Files you cannot redistribute" below) and still
  record its URL in `SOURCES.md` so others can download it.

### Patient and staff names (applies to every source, external-dev and external-test)

- **Reject a document if the patient looks real**: a realistic full name, a plausible
  phone number or address, or anything else that could identify a person. Accept only
  obvious placeholders ("John Doe", "TEST, PATIENT", "Sample Patient", "Mr. DEMO", a report
  code such as "MR.BC0153"). When in doubt, reject.
- **Staff names are acceptable** (ordering physician, pathologist, lab director, technician)
  when they appear on a publisher's **own official sample** report.
- **Never copy any person's name** (patient, physician or staff) into labels, `SOURCES.md`,
  READMEs or anything else in this repository. Labels record only the printed test rows and
  the patient's age and sex.

## Current set

14 reports listed in `SOURCES.md`. Since v2 this set is **external-dev**: it was used to
develop v2 (layout-agnostic parser, more unit spellings), so v2 scores on it are labelled
"seen during development" and are not a held-out result. The fresh held-out set is in
`eval/external_test/`.

- v1 (tag `eval-freeze`): 36 scored rows (18 abnormal); 11 rows excluded because ClearLab v1
  did not accept their printed unit (Drlogy: 6 `cumm`, 3 `mill/cumm`; Flabs: 1 `gm%`,
  1 `Million/cumm`).
- v2: those units are now supported, so all 47 rows (22 abnormal) are scored and none is
  excluded.

To reproduce:

```
python -m eval.external.fetch
python -m eval.evaluate --split external-dev --config full --config baseline
```

Labels live in `labels/ext_NN.json`; each also lists `excluded_rows`: rows for supported tests
whose printed unit ClearLab does not accept, left out of scoring per the rules below and
reported separately in the main README.

## Adding a report

1. Save the page as an image or PDF in `eval/external/reports/`, named `ext_01.png`,
   `ext_02.pdf`, … (only the first page of a PDF is read).
2. Create `eval/external/reports/ext_01.json` next to it (format below), labelling **every**
   result row that the pipeline supports (see `clearlab/analytes.py`). Skip tests ClearLab
   does not support.
3. Add a line to `eval/external/SOURCES.md`: file name, source URL, publisher, licence or
   terms, date downloaded.
4. Run the evaluation:

   ```
   python -m eval.evaluate --split external --config full --config baseline
   ```

## Ground-truth format

```json
{
  "id": "ext_01",
  "source_url": "https://example.org/sample-cbc-report.pdf",
  "patient": {"age": 45, "sex": "male"},
  "rows": [
    {"analyte": "hemoglobin", "printed_name": "Haemoglobin", "value": 13.2, "unit": "g/dL",
     "range_text": "13.0 - 17.0", "flag": "", "status": "ok"},
    {"analyte": "wbc", "printed_name": "Total Leucocyte Count", "value": 11800, "unit": "/mm3",
     "range_text": "4000 - 11000", "flag": "H", "status": "high"}
  ]
}
```

Labelling rules:

- `analyte`: the key from `clearlab/analytes.py`.
- `value`: the number exactly as printed (decimal commas become dots, thousands separators
  are removed).
- `unit`: the unit as printed; it must be one ClearLab accepts for that analyte
  (`clearlab.units.units_for(key)`). If the printed unit is not supported, leave the row out.
- `status`: `low`, `high` or `ok` **according to the range printed on that report** (the
  lab's own judgement). If the report prints no range, use the ABIM range for the stated age
  and sex (`clearlab.reference.select_range`).
- `patient`: the age and sex printed on the sample report. If the report shows none, use
  `{"age": null, "sex": null}`; ClearLab then only uses ranges that do not depend on sex.
- Label by reading the original document, never by copying the pipeline's output.

## Files you cannot redistribute

If a sample's terms do not allow copying it into a public repository, keep the image out of
git by naming it with a `.local` marker (`ext_07.local.png` with `ext_07.local.json`);
`.gitignore` excludes those. The evaluation still uses them on your machine, and `SOURCES.md`
tells others where to download the file.

## Results

Report external results separately from the synthetic test-split results in the main README,
with the number of reports and rows, since the set is small.
