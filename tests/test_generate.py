import hashlib
import json

import pytest

from clearlab import units
from clearlab.analytes import ANALYTES
from clearlab.reference import classify, select_range
from eval import generate as gen

INDICES = (0, 7, 42)


@pytest.fixture(scope="module")
def reports():
    return {i: gen.generate_report(i) for i in INDICES}


def _parse(text: str, decimal_comma: bool) -> float:
    if decimal_comma:
        text = text.replace(" ", "").replace(",", ".")
    return float(text.replace(",", ""))


def test_generation_is_deterministic(reports):
    for i in INDICES:
        img, truth, q = gen.generate_report(i)
        img0, truth0, q0 = reports[i]
        assert truth == truth0
        assert hashlib.sha256(gen.encode_jpeg(img, q)).digest() == \
            hashlib.sha256(gen.encode_jpeg(img0, q0)).digest()


def test_different_seeds_differ():
    _, a, _ = gen.generate_report(0, seed=1)
    _, b, _ = gen.generate_report(0, seed=2)
    assert a["rows"] != b["rows"]


def test_ground_truth_is_self_consistent(reports):
    for _, truth, _ in reports.values():
        assert truth["synthetic"] is True
        assert len(truth["rows"]) >= gen.MIN_ROWS
        p = truth["patient"]
        for r in truth["rows"]:
            key = r["analyte"]
            assert key in ANALYTES
            assert r["printed_name"] in ANALYTES[key].synonyms
            # printed text parses back to the stored value
            assert _parse(r["value_text"], truth["decimal_comma"]) == pytest.approx(r["value"])
            # printed unit resolves to the stored unit, and the canonical value follows from it
            assert units.resolve_unit(key, r["unit_text"]) == units.resolve_unit(key, r["unit"])
            assert units.to_canonical(key, r["value"], r["unit"]) == pytest.approx(r["canonical_value"], rel=1e-6)
            assert r["canonical_unit"] == ANALYTES[key].canonical_unit
            # status is the code-computed comparison against the cited range
            rr = select_range(key, p["age"], p["sex"])
            assert classify(r["canonical_value"], rr) == r["status"]
            assert r["flag"] == {"low": "L", "high": "H", "ok": ""}[r["status"]]


def test_ground_truth_is_json_serializable(reports):
    for _, truth, _ in reports.values():
        json.dumps(truth)


def test_degradation_params_in_bounds(reports):
    for img, truth, q in reports.values():
        d = truth["degradation"]
        assert abs(d["rotation_deg"]) <= 3.0
        assert 0 <= d["blur_radius"] <= 2.0
        assert 0.6 <= d["scale"] <= 1.0
        assert 50 <= q <= 92
        assert img.size[0] <= gen.PAGE_W


def test_split_is_fixed_and_disjoint():
    s = gen.split_ids()
    assert len(s) == gen.N_TOTAL
    assert sum(v == "dev" for v in s.values()) == 50
    assert sum(v == "test" for v in s.values()) == 100
    assert gen.split_ids() == s


def test_unit_systems_and_spellings_are_valid():
    for system in gen.UNIT_SYSTEMS.values():
        assert set(system) == set(ANALYTES)
        for key, opts in system.items():
            for u in opts:
                assert units.is_supported(key, u), (key, u)
    for unit, spellings in gen.UNIT_SPELLINGS.items():
        for s in spellings:
            assert units.normalize_unit(s) == units.normalize_unit(unit)


def test_main_writes_files_and_manifest(tmp_path):
    assert gen.main(["--out", str(tmp_path), "--n", "4", "--n-dev", "2"]) == 0
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["files"]) == 8
    assert len(list((tmp_path / "dev").glob("*.jpg"))) == 2
    assert len(list((tmp_path / "test").glob("*.json"))) == 2
