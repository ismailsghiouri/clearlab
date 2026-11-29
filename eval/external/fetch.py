"""Download the external sample reports and rasterize page 1 for the evaluation.

The sample PDFs are published by third parties without an open licence, so they are not
stored in this repository. Only our hand-written ground-truth labels are
(eval/external/labels/ext_NN.json, each with its source URL). This script downloads each PDF,
checks it against the SHA-256 recorded in the label (when present), and renders page 1 at
200 dpi (the same resolution the app uses for PDFs) to eval/external/reports/ext_NN.local.png,
which .gitignore keeps out of git.

The same script serves the fresh external-test set (eval/external_test/, --set test).

Usage (from the repo root):
    python -m eval.external.fetch              # external-dev: download and rasterize all
    python -m eval.external.fetch --set test   # external-test (eval/external_test/)
    python -m eval.external.fetch --record     # also store each PDF's SHA-256 in its label
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import pypdfium2 as pdfium

HERE = Path(__file__).resolve().parent
SETS = {"dev": HERE, "test": HERE.parent / "external_test"}
DPI = 200
USER_AGENT = "Mozilla/5.0 (compatible; ClearLab-eval/1.0)"


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def rasterize_first_page(pdf_bytes: bytes, out: Path) -> None:
    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        pdf[0].render(scale=DPI / 72).to_pil().convert("RGB").save(out)
    finally:
        pdf.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--record", action="store_true", help="store each PDF's SHA-256 in its label")
    ap.add_argument("--set", choices=list(SETS), default="dev", help="external-dev or external-test")
    args = ap.parse_args(argv)
    labels, reports = SETS[args.set] / "labels", SETS[args.set] / "reports"
    reports.mkdir(exist_ok=True)
    failed = 0
    for label_path in sorted(labels.glob("*.json")):
        label = json.loads(label_path.read_text(encoding="utf-8"))
        rid, url = label["id"], label["source_url"]
        try:
            data = download(url)
        except Exception as e:  # noqa: BLE001 - report and continue with the others
            print(f"{rid}: download failed ({e})", file=sys.stderr)
            failed += 1
            continue
        if b"%PDF" not in data[:1024]:  # some servers prepend whitespace before the header
            print(f"{rid}: not a PDF (the source may have moved): {url}", file=sys.stderr)
            failed += 1
            continue
        digest = hashlib.sha256(data).hexdigest()
        if args.record:
            label["sha256"] = digest
            label_path.write_text(json.dumps(label, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        elif label.get("sha256") and label["sha256"] != digest:
            print(f"{rid}: WARNING the source file changed since it was labelled", file=sys.stderr)
        rasterize_first_page(data, reports / f"{rid}.local.png")
        print(f"{rid}: ok ({label['publisher']}, {label['title']})")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
