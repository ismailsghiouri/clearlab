"""Evaluate the reading pipeline on the synthetic reports.

Usage (from the repo root, after `python -m eval.generate --check` and
`python -m eval.generate --set v2 --check`):
    python -m eval.evaluate                               # dev split, all configurations
    python -m eval.evaluate --split dev2 --config full    # v2-layout dev split, one configuration
    python -m eval.evaluate --split external-dev          # public samples seen during development
    python -m eval.evaluate --split test --final          # held-out splits (final run only):
    python -m eval.evaluate --split test2 --final         #   test, test2, external-test
    python -m eval.evaluate --split external-test --final

Splits:
    dev, test               v1 synthetic layouts (eval/data/)
    dev21, test21           v2.1 synthetic reports with the v2.1 analytes (eval/data_v21/)
    dev2, test2             v2 synthetic layouts (eval/data_v2/)
    external-dev            14 public sample reports (eval/external/), used for v2 development
    external-test           fresh public sample reports (eval/external_test/), never used for
                            development; ground truth written before the pipeline ran on them

Held-out splits must not be used while developing or tuning, so they only run with --final.
Results are written to eval/results/v21/<split>.json and merged into eval/results_v21.json.
The v1 results (eval/results/*.json, eval/results.json) are frozen at eval-freeze and the v2
results (eval/results/v2/, eval/results_v2.json) at eval-freeze-v2; this script never writes them.

Splits made before v2.1 only label the 23 v2 tests, so on them the rows ClearLab outputs for a
v2.1 test (sodium, CRP, ...) are not scored (they would otherwise count as spurious).

Metrics (one predicted row per analyte, matched to ground truth by analyte):
    name / value / unit accuracy  share of ground-truth rows whose field was read correctly
                                   (a missed row counts as wrong for every field; a unit is
                                   correct when it converts identically, e.g. IU/L for U/L)
    abnormal sensitivity          abnormal rows labelled with the correct direction (Low/High)
    abnormal flagged              abnormal rows labelled Low, High or Check (not silently Normal)
    false-reassurance rate        abnormal rows labelled Normal
    errors caught by Check        rows with a wrong value/unit/test (incl. spurious rows) marked Check
    check rate on correct rows    correctly read rows still marked Check (cost of caution)
    needless check rate           (v2.1) the same, excluding rows that must be Check whatever their
                                   value (below): correctly read rows that could have had a status
    required Check honored        (v2.1) rows that must be Check whatever their value (sex hormones,
                                   a CRP that does not say whether it is hs-CRP) and were; these rows
                                   count in neither the abnormal nor the normal rows
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from clearlab import units
from clearlab.ocr import NO_PREPROCESS
from clearlab.pipeline import CHECK, DEFAULT_OPTIONS, Options, analyze

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RESULTS = HERE / "results" / "v21"
COMBINED = HERE / "results_v21.json"
SPLIT_DIRS = {
    "dev": DATA / "dev", "test": DATA / "test",
    "dev2": HERE / "data_v2" / "dev", "test2": HERE / "data_v2" / "test",
    "external-dev": HERE / "external" / "reports",
    "external-test": HERE / "external_test" / "reports",
    "dev21": HERE / "data_v21" / "dev", "test21": HERE / "data_v21" / "test",
}
HELD_OUT = ("test", "test2", "external-test", "test21")
V21_SPLITS = ("dev21", "test21")
# The tests labelled in the splits made before v2.1.
V2_ANALYTES = frozenset({
    "hemoglobin", "hematocrit", "rbc", "wbc", "platelets", "mcv", "ferritin", "iron", "glucose",
    "hba1c", "total_cholesterol", "ldl", "hdl", "triglycerides", "creatinine", "bun", "urea",
    "alt", "ast", "ggt", "bilirubin", "tsh", "ft4"})

CONFIGS: dict[str, Options] = {
    # Full pipeline.
    "full": DEFAULT_OPTIONS,
    # Ablation baseline: raw image to Tesseract, no "Check" gating (always outputs a status).
    "baseline": Options(preprocess=NO_PREPROCESS, check_gating=False),
    # Single-component ablations.
    "no_preprocess": Options(preprocess=NO_PREPROCESS),
    "no_check": Options(check_gating=False),
    "cited_range_only": Options(use_printed_range=False),
}


def _same(a: float | None, b: float) -> bool:
    return a is not None and abs(a - b) <= 1e-9 * max(1.0, abs(b))


def _same_unit(key: str, pred: str | None, truth: str) -> bool:
    """Units are equal when they convert identically (IU/L = U/L, µIU/mL = mIU/L)."""
    if pred is None or not units.is_supported(key, pred):  # unresolved: the raw printed text
        return False
    return all(_same(units.to_canonical(key, x, pred), units.to_canonical(key, x, truth)) for x in (1.0, 10.0))


def score_report(truth: dict, results: list[dict], scored: frozenset[str] | None = None) -> dict:
    """Per-report counts. ``scored``: only these analytes are scored (None: all)."""
    pred = {r["analyte"]: r for r in results if scored is None or r["analyte"] in scored}
    c = dict.fromkeys(("rows", "name", "value", "unit", "all_fields", "abnormal", "abn_correct",
                       "abn_flagged", "abn_reassured", "errors", "errors_checked", "correct",
                       "correct_checked", "spurious", "normal", "normal_ok", "must_check",
                       "must_check_ok", "optional_correct", "optional_correct_checked"), 0)
    truth_keys = set()
    for t in truth["rows"]:
        key = t["analyte"]
        truth_keys.add(key)
        c["rows"] += 1
        p = pred.get(key)
        abnormal = t["status"] in ("low", "high")
        must_check = t["status"] == CHECK
        c["abnormal"] += abnormal
        c["must_check"] += must_check
        c["normal"] += not abnormal and not must_check
        if p is None:
            if abnormal:
                pass  # missed: neither detected nor reassured
            continue
        name_ok = True
        value_ok = _same(p["v"], t["value"])
        unit_ok = _same_unit(key, p["unit"], t["unit"])
        c["name"] += name_ok
        c["value"] += value_ok
        c["unit"] += unit_ok
        fields_ok = name_ok and value_ok and unit_ok
        c["all_fields"] += fields_ok
        if abnormal:
            c["abn_correct"] += p["status"] == t["status"]
            c["abn_flagged"] += p["status"] in ("low", "high", CHECK)
            c["abn_reassured"] += p["status"] == "ok"
        elif must_check:
            c["must_check_ok"] += p["status"] == CHECK
        else:
            c["normal_ok"] += p["status"] == "ok"
        if fields_ok:
            c["correct"] += 1
            c["correct_checked"] += p["status"] == CHECK
            if not must_check:
                c["optional_correct"] += 1
                c["optional_correct_checked"] += p["status"] == CHECK
        else:
            c["errors"] += 1
            c["errors_checked"] += p["status"] == CHECK
    for key, p in pred.items():
        if key not in truth_keys:
            c["spurious"] += 1
            c["errors"] += 1
            c["errors_checked"] += p["status"] == CHECK
    return c


Z95 = 1.959963984540054


def wilson(k: int, n: int, z: float = Z95) -> list[float] | None:
    """95% Wilson score interval for k successes out of n (None when n == 0)."""
    if not n:
        return None
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z / (1 + z * z / n) * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


def denominators(s: dict) -> dict[str, int]:
    """Denominator of each proportion in a summary (also works on the frozen v1 summaries)."""
    rows, abn = s["rows"], s["abnormal_rows"]
    must = s.get("required_check_rows", 0)
    correct = round((s["row_accuracy_all_fields"] or 0) * rows)
    return {"name_accuracy": rows, "value_accuracy": rows, "unit_accuracy": rows,
            "row_accuracy_all_fields": rows, "abnormal_sensitivity": abn, "abnormal_flagged": abn,
            "false_reassurance_rate": abn, "normal_specificity": rows - abn - must,
            "errors_caught_by_check": s["error_rows"], "check_rate_on_correct_rows": correct,
            "required_check_honored": must,
            "needless_check_rate": s.get("optional_correct_rows", 0)}


def ci95(s: dict) -> dict[str, dict]:
    """Numerator, denominator and Wilson 95% interval for every proportion in a summary.

    Numerators are recovered as round(rate * n); with rates stored to 4 decimals and n < 2000
    this is exact.
    """
    out = {}
    for key, n in denominators(s).items():
        rate = s.get(key)
        k = None if rate is None else round(rate * n)
        out[key] = {"k": k, "n": n, "ci95": None if k is None else wilson(k, n)}
    return out


def summarize(counts: list[dict]) -> dict:
    tot = {k: sum(c[k] for c in counts) for k in counts[0]}
    div = lambda a, b: round(a / b, 4) if b else None  # noqa: E731
    s = _summary(tot, len(counts), div)
    s["ci95"] = {k: v["ci95"] for k, v in ci95(s).items()}
    return s


def _summary(tot: dict, reports: int, div) -> dict:
    return {
        "reports": reports,
        "rows": tot["rows"],
        "name_accuracy": div(tot["name"], tot["rows"]),
        "value_accuracy": div(tot["value"], tot["rows"]),
        "unit_accuracy": div(tot["unit"], tot["rows"]),
        "row_accuracy_all_fields": div(tot["all_fields"], tot["rows"]),
        "abnormal_rows": tot["abnormal"],
        "abnormal_sensitivity": div(tot["abn_correct"], tot["abnormal"]),
        "abnormal_flagged": div(tot["abn_flagged"], tot["abnormal"]),
        "false_reassurance_rate": div(tot["abn_reassured"], tot["abnormal"]),
        "normal_specificity": div(tot["normal_ok"], tot["normal"]),
        "error_rows": tot["errors"],
        "spurious_rows": tot["spurious"],
        "errors_caught_by_check": div(tot["errors_checked"], tot["errors"]),
        "check_rate_on_correct_rows": div(tot["correct_checked"], tot["correct"]),
        "required_check_rows": tot["must_check"],
        "required_check_honored": div(tot["must_check_ok"], tot["must_check"]),
        "optional_correct_rows": tot["optional_correct"],
        "needless_check_rate": div(tot["optional_correct_checked"], tot["optional_correct"]),
    }


def scored_analytes(split: str) -> frozenset[str] | None:
    """Analytes scored on a split: the splits made before v2.1 only label the v2 tests."""
    return None if split in V21_SPLITS else V2_ANALYTES


def _run_one(args: tuple[str, str, str]) -> tuple[str, dict, list[dict]]:
    path, config, split = args
    truth = json.loads(truth_path(Path(path)).read_text(encoding="utf-8"))
    p = truth["patient"]
    results = analyze(path, p.get("age"), p.get("sex"), CONFIGS[config])
    return truth.get("id", Path(path).stem), score_report(truth, results, scored_analytes(split)), results


IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".pdf")


def truth_path(image: Path) -> Path:
    """Ground truth next to the image, or (external sets) in <set>/labels/<id>.json."""
    local = image.with_suffix(".json")
    if local.exists():
        return local
    return image.parent.parent / "labels" / (image.name.split(".")[0] + ".json")


def split_dir(split: str) -> Path:
    return SPLIT_DIRS[split]


def evaluate(split: str, config: str, workers: int | None = None) -> tuple[dict, dict]:
    folder = split_dir(split)
    images = sorted(p for p in folder.glob("*") if p.suffix.lower() in IMAGE_SUFFIXES
                    and truth_path(p).exists())
    if not images:
        hint = {"external-dev": "run: python -m eval.external.fetch",
                "external-test": "run: python -m eval.external.fetch --set test",
                "dev2": "run: python -m eval.generate --set v2 --check",
                "test2": "run: python -m eval.generate --set v2 --check",
                "dev21": "run: python -m eval.generate --set v21 --check",
                "test21": "run: python -m eval.generate --set v21 --check"}.get(
                    split, "run: python -m eval.generate --check")
        raise SystemExit(f"No labelled images in {folder} ({hint})")
    with ProcessPoolExecutor(max_workers=workers) as ex:
        out = list(ex.map(_run_one, [(str(p), config, split) for p in images]))
    per_report = {rid: {"counts": c, "results": r} for rid, c, r in out}
    return summarize([c for _, c, _ in out]), per_report


ROWS = [
    ("Test name accuracy", "name_accuracy"), ("Value accuracy", "value_accuracy"),
    ("Unit accuracy", "unit_accuracy"), ("All three fields correct", "row_accuracy_all_fields"),
    ("Abnormal sensitivity (correct Low/High)", "abnormal_sensitivity"),
    ("Abnormal flagged (Low/High/Check)", "abnormal_flagged"),
    ("False-reassurance rate (abnormal -> Normal)", "false_reassurance_rate"),
    ("Normal rows labelled Normal", "normal_specificity"),
    ("Errors caught by Check", "errors_caught_by_check"),
    ("Check rate on correctly read rows", "check_rate_on_correct_rows"),
    ("Needless Check (correct rows, excluding required Check)", "needless_check_rate"),
    ("Required Check honored (sex hormones, unclear CRP)", "required_check_honored"),
]


def cell(s: dict, key: str) -> str:
    """'85.9% (744/866) [83.4–88.1]': rate, counts and 95% Wilson interval."""
    c = ci95(s)[key]
    if s.get(key) is None or c["ci95"] is None:
        return "n/a"
    lo, hi = c["ci95"]
    return f"{100 * s[key]:.1f}% ({c['k']}/{c['n']}) [{100 * lo:.1f}–{100 * hi:.1f}]"


def markdown_table(summaries: dict[str, dict]) -> str:
    names = list(summaries)
    lines = ["| Metric | " + " | ".join(names) + " |", "|---|" + "---:|" * len(names)]
    for label, key in ROWS:
        lines.append(f"| {label} | " + " | ".join(cell(summaries[n], key) for n in names) + " |")
    first = summaries[names[0]]
    lines.append(f"\n{first['reports']} reports, {first['rows']} result rows, "
                 f"{first['abnormal_rows']} abnormal. Cells: rate (k/n) [95% Wilson interval].")
    return "\n".join(lines)


def ci_tables(configs: tuple[str, ...] = ("full", "baseline")) -> str:
    """README tables with 95% Wilson intervals for every split: v1, v2 and v2.1.

    Reads the saved results only; runs nothing.
    """
    parts = []
    for title, path in (("v1 (eval-freeze)", HERE / "results.json"), ("v2", HERE / "results_v2.json"),
                        ("v2.1", COMBINED)):
        if not path.exists():
            continue
        splits = json.loads(path.read_text(encoding="utf-8"))["splits"]
        for split, by_cfg in splits.items():
            chosen = {c: by_cfg[c] for c in configs if c in by_cfg}
            parts.append(f"### {title}: {split}\n\n{markdown_table(chosen)}\n")
    return "\n".join(parts)


def write_combined() -> Path:
    """Merge every eval/results/v21/<split>.json into eval/results_v21.json, with run metadata."""
    import subprocess

    import pytesseract

    import clearlab.ocr  # noqa: F401  (configures the Tesseract binary path on import)

    def run(cmd: list[str]) -> str:
        try:
            return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()
        except Exception:  # noqa: BLE001
            return "unknown"

    combined = {
        "git_commit": run(["git", "rev-parse", "HEAD"]),
        "tesseract_version": str(pytesseract.get_tesseract_version()),
        "splits": {},
    }
    for split in SPLIT_DIRS:
        f = RESULTS / f"{split}.json"
        if f.exists():
            combined["splits"][split] = json.loads(f.read_text(encoding="utf-8"))["summary"]
    out = COMBINED
    out.write_text(json.dumps(combined, indent=2) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", choices=list(SPLIT_DIRS), default="dev")
    ap.add_argument("--config", choices=list(CONFIGS), action="append",
                    help="configuration(s) to run (default: all)")
    ap.add_argument("--final", action="store_true", help="required to run on the held-out test split")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--ci-table", action="store_true",
                    help="print the saved v1, v2 and v2.1 results with 95%% Wilson intervals (runs nothing)")
    args = ap.parse_args(argv)
    if args.ci_table:
        sys.stdout.reconfigure(encoding="utf-8")
        print(ci_tables())
        return 0
    if args.split in HELD_OUT and not args.final:
        print(f"The {args.split} split is held out. Run it only once, for the final numbers, with --final.",
              file=sys.stderr)
        return 2

    configs = args.config or list(CONFIGS)
    summaries, details = {}, {}
    for cfg in configs:
        summaries[cfg], details[cfg] = evaluate(args.split, cfg, args.workers)
        print(f"{cfg}: {json.dumps(summaries[cfg])}", flush=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"{args.split}.json"
    out.write_text(json.dumps({"split": args.split, "summary": summaries}, indent=2) + "\n", encoding="utf-8")
    (RESULTS / f"{args.split}_details.json").write_text(
        json.dumps(details, indent=1, default=str) + "\n", encoding="utf-8")
    print()
    print(markdown_table(summaries))
    print(f"\nWrote {out} and {write_combined()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
