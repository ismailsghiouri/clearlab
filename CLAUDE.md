# ClearLab — project rules

## Context
- Hackathon: Devpost "AI for Medicine". Deadline: **Dec 5, 2026, 04:45 GMT**.
- The repo is public. The app must run at submission time — never leave `main` broken.

## Language
- English only everywhere: UI text, code, identifiers, comments, docs, commit messages, file names.

## Pipeline
1. **OCR**: Tesseract, language `eng`.
2. **Extract** test name, value, and unit from the OCR text.
3. **Convert** each value to the test's canonical unit.
4. **Compare** with reference ranges selected by age and sex. This is computed in code — never by an LLM.
5. **Explain** in plain English. Never give a diagnosis or treatment advice.
6. **Flag** uncertain OCR readings with status `"Check"` instead of guessing.

## Data and sources
- Every reference range must cite its source (stored next to the range in code/data).
- No real patient data anywhere in the repo. All samples and test data are synthetic.

## Reproducibility
- Fixed random seeds.
- Pinned versions in `requirements.txt` (`package==x.y.z`).

## Evaluation (mandatory)
- Held-out synthetic test set, never used for development or tuning.
- Metrics:
  - per-field extraction accuracy (test name, value, unit)
  - abnormal-value sensitivity
  - false-reassurance rate (abnormal value labeled Normal)
  - share of errors caught by "Check"
- Plus an ablation baseline for comparison.

## README must include
- What it does
- How to run
- Dependencies
- How to reproduce the evaluation
- Results table
- Attributions
- One line disclosing AI tools: Claude Design for the UI, Claude Code for the code.

## v2 plan
1. The 14 external reports become "external-dev": allowed for development
   from now on. Report v2 scores on them clearly labelled "seen during
   development". Keep v1 numbers frozen at `eval-freeze`.
2. Make the parser layout-agnostic: classify tokens on each line by type
   (test name, number, flag word like Normal/High/Low/H/L, range pattern,
   unit) instead of relying on column order. Support value-flag-range-unit
   and other real-world orders, and units like K/mcL, gm%, x10E3/uL.
3. Extend eval/generate.py with synthetic layouts copying those real
   column orders and units (new seed; keep the old test split untouched).
4. Decimal-shift guard: don't trigger it when the lab's printed H/L flag or
   printed range agrees with the reading (fixes ALT 206 / GGT 263).
5. Tune on dev + external-dev only, until external-dev is clearly usable.
6. Collect a fresh external-test set: 15+ public sample reports from
   sources NOT used before, same licence rules, ground truth written
   before running the pipeline on them. Show me the list before scoring.
7. Freeze as `eval-freeze-v2`, run the final eval ONCE on the synthetic
   test split + fresh external-test, update the README with v1 and v2
   side by side (what failed in v1, what changed), push. The live app
   redeploys automatically.
