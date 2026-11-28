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
