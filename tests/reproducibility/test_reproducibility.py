"""V4 — reproducibility lane: deterministic EVIDENCE, a pinned weight-checksum + metric manifest with a
real non-regression/corruption bite, and model-card completeness. The weight files are git-ignored (they
ride LFS / a release attachment), so the checksum is verified only when present and skipped — never failed —
when absent (the normal fresh-clone path)."""
from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "docs" / "models" / "REPRODUCIBILITY.json"


def _load(name):                                                 # scripts/ is not a package (cf. test_evidence)
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    if spec is None or not (ROOT / "scripts" / f"{name}.py").exists():
        pytest.fail(f"scripts/{name}.py not found")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


be = _load("build_evidence")
repro = _load("reproducibility")


# --------------------------------------------------------------------------- determinism
def test_gather_evidence_is_deterministic():
    a = be.gather_evidence()
    b = be.gather_evidence()
    assert a == b                                                 # seeded → identical across runs
    assert be.render_markdown(a) == be.render_markdown(b)         # → EVIDENCE.md regenerates with no drift


# --------------------------------------------------------------------------- manifest integrity
def test_manifest_pins_committed_model_numbers():
    assert MANIFEST.exists(), "docs/models/REPRODUCIBILITY.json must be committed"
    pinned = json.loads(MANIFEST.read_text(encoding="utf-8"))["models"]
    assert pinned, "manifest pins at least one model"
    for name, entry in pinned.items():
        md = ROOT / "docs" / "models" / name / "metrics.json"
        assert md.exists(), f"pinned model {name} has a committed metrics.json"
        m = json.loads(md.read_text(encoding="utf-8"))
        assert abs(entry["metrics"]["mean_iou"] - m["mean_iou"]) < 1e-9
        assert abs(entry["metrics"]["overall_accuracy"] - m["overall_accuracy"]) < 1e-9
        assert isinstance(entry["weights_sha256"], str) and len(entry["weights_sha256"]) == 64
        assert "seed" in entry["config"]


def test_verify_passes_on_current_tree():
    assert repro.verify() == []                                  # the committed tree is self-consistent


# --------------------------------------------------------------------------- non-regression bite
def test_verify_fails_when_pinned_floor_raised_above_achieved(tmp_path):
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    name = next(iter(data["models"]))
    data["models"][name]["floor"]["mean_iou"] = 0.99             # impossible floor → must be flagged
    alt = tmp_path / "manifest.json"
    alt.write_text(json.dumps(data), encoding="utf-8")
    fails = repro.verify(manifest_path=alt)
    assert any("mean_iou" in f and name in f for f in fails)


# --------------------------------------------------------------------------- weight integrity
def test_weight_checksum_detected_when_present_else_skipped(tmp_path):
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    name = next(iter(data["models"]))
    weights = ROOT / "docs" / "models" / name / data["models"][name]["weights_file"]

    # corrupt the pinned sha → if the real weight is present, verify() must flag it; if absent, skip+pass
    data["models"][name]["weights_sha256"] = "0" * 64
    alt = tmp_path / "m.json"
    alt.write_text(json.dumps(data), encoding="utf-8")
    fails = repro.verify(manifest_path=alt)
    if weights.exists():
        assert any("sha256" in f.lower() and name in f for f in fails)
    else:
        assert all("sha256" not in f.lower() for f in fails)     # absent weights are never a failure


# --------------------------------------------------------------------------- model-card completeness
REQUIRED_CARD_SECTIONS = ("Training data", "Held-out metrics", "Intended use", "License")


@pytest.mark.parametrize("model_dir", sorted(repro.model_dirs()), ids=lambda p: p.name)
def test_every_model_has_complete_card_and_metrics(model_dir):
    card = model_dir / "MODEL_CARD.md"
    assert card.exists(), f"{model_dir.name} must ship a MODEL_CARD.md"
    text = card.read_text(encoding="utf-8")
    for section in REQUIRED_CARD_SECTIONS:
        assert section in text, f"{model_dir.name} model card missing '{section}'"
    assert (model_dir / "metrics.json").exists()


# --------------------------------------------------------------------------- CI lane wired
def test_reproducibility_ci_workflow_exists_and_regenerates():
    wf = ROOT / ".github" / "workflows" / "reproducibility.yml"
    assert wf.exists(), "the reproducibility CI lane must exist"
    text = wf.read_text(encoding="utf-8")
    assert "build_evidence.py" in text and "reproducibility.py" in text
    assert "diff" in text.lower(), "the lane must assert EVIDENCE regenerates with no drift"
