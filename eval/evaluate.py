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
    dev2, test2             v2 synthetic layouts (eval/data_v2/)
    external-dev            14 public sample reports (eval/external/), used for v2 development
    external-test           fresh public sample reports (eval/external_test/), never used for
                            development; ground truth written before the pipeline ran on them

Held-out splits must not be used while developing or tuning, so they only run with --final.
Results are written to eval/results/v2/<split>.json and merged into eval/results_v2.json.
The v1 results (eval/results/*.json, eval/results.json) are kept as frozen at eval-freeze.

Metrics (one predicted row per analyte, matched to ground truth by analyte):
    name / value / unit accuracy  share of ground-truth rows whose field was read correctly
                                   (a missed row counts as wrong for every field; a unit is
                                   correct when it converts identically, e.g. IU/L for U/L)
    abnormal sensitivity          abnormal rows labelled with the correct direction (Low/High)
    abnormal flagged              abnormal rows labelled Low, High or Check (not silently Normal)
    false-reassurance rate        abnormal rows labelled Normal
    errors caught by Check        rows with a wrong value/unit/test (incl. spurious rows) marked Check
    check rate on correct rows    correctly read rows still marked Check (cost of caution)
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
RESULTS = HERE / "results" / "v2"
SPLIT_DIRS = {
    "dev": DATA / "dev", "test": DATA / "test",
    "dev2": HERE / "data_v2" / "dev", "test2": HERE / "data_v2" / "test",
    "external-dev": HERE / "external" / "reports",
    "external-test": HERE / "external_test" / "reports",
}
HELD_OUT = ("test", "test2", "external-test")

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


def score_report(truth: dict, results: list[dict]) -> dict:
    """Per-report counts."""
    pred = {r["analyte"]: r for r in results}
    c = dict.fromkeys(("rows", "name", "value", "unit", "all_fields", "abnormal", "abn_correct",
                       "abn_flagged", "abn_reassured", "errors", "errors_checked", "correct",
                       "correct_checked", "spurious", "normal", "normal_ok"), 0)
    truth_keys = set()
    for t in truth["rows"]:
        key = t["analyte"]
        truth_keys.add(key)
        c["rows"] += 1
        p = pred.get(key)
        abnormal = t["status"] in ("low", "high")
        c["abnormal"] += abnormal
        c["normal"] += not abnormal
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
        else:
            c["normal_ok"] += p["status"] == "ok"
        if fields_ok:
            c["correct"] += 1
            c["correct_checked"] += p["status"] == CHECK
        else:
            c["errors"] += 1
            c["errors_checked"] += p["status"] == CHECK
    for key, p in pred.items():
        if key not in truth_keys:
            c["spurious"] += 1
            c["errors"] += 1
            c["errors_checked"] += p["status"] == CHECK
    return c


def summarize(counts: list[dict]) -> dict:
    tot = {k: sum(c[k] for c in counts) for k in counts[0]}
    div = lambda a, b: round(a / b, 4) if b else None  # noqa: E731
    return {
        "reports": len(counts),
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
    }


def _run_one(args: tuple[str, str]) -> tuple[str, dict, list[dict]]:
    path, config = args
    truth = json.loads(truth_path(Path(path)).read_text(encoding="utf-8"))
    p = truth["patient"]
    results = analyze(path, p.get("age"), p.get("sex"), CONFIGS[config])
    return truth.get("id", Path(path).stem), score_report(truth, results), results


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
                "test2": "run: python -m eval.generate --set v2 --check"}.get(
                    split, "run: python -m eval.generate --check")
        raise SystemExit(f"No labelled images in {folder} ({hint})")
    with ProcessPoolExecutor(max_workers=workers) as ex:
        out = list(ex.map(_run_one, [(str(p), config) for p in images]))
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
]


def markdown_table(summaries: dict[str, dict]) -> str:
    names = list(summaries)
    lines = ["| Metric | " + " | ".join(names) + " |", "|---|" + "---:|" * len(names)]
    for label, key in ROWS:
        cells = []
        for n in names:
            v = summaries[n][key]
            cells.append("n/a" if v is None else f"{100 * v:.1f}%")
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    first = summaries[names[0]]
    lines.append(f"\n{first['reports']} reports, {first['rows']} result rows, "
                 f"{first['abnormal_rows']} abnormal.")
    return "\n".join(lines)


def write_combined() -> Path:
    """Merge every eval/results/v2/<split>.json into eval/results_v2.json, with run metadata."""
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
    out = HERE / "results_v2.json"
    out.write_text(json.dumps(combined, indent=2) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", choices=list(SPLIT_DIRS), default="dev")
    ap.add_argument("--config", choices=list(CONFIGS), action="append",
                    help="configuration(s) to run (default: all)")
    ap.add_argument("--final", action="store_true", help="required to run on the held-out test split")
    ap.add_argument("--workers", type=int, default=None)
    args = ap.parse_args(argv)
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
