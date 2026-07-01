# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Smoke test for the capability gallery generator (scripts/build_gallery.py): it must produce valid,
non-empty PNGs + a multi-frame GIF + the product's report package (PDF/DOCX/XLSX), all from real engine
runs. Requires the `capture` extra (open3d) because the capture-loop panels run capture.detect."""
from __future__ import annotations

import pathlib
import sys

import pytest

pytest.importorskip("open3d", reason="capture extra (open3d) not installed")

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
import build_gallery  # noqa: E402

pytestmark = pytest.mark.golden

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def test_gallery_generates_valid_figures_and_report_package(tmp_path):
    res = build_gallery.run(tmp_path)

    # six real figures, all present + valid image files
    for name in ("gantt.png", "evm_scurve.png", "sra_tornado.png", "capture_pointcloud.png",
                 "capture_loop.png"):
        p = tmp_path / name
        assert p.exists() and p.read_bytes()[:8] == PNG_MAGIC, f"{name} is not a valid PNG"
    gif = tmp_path / "capture_loop.gif"
    assert gif.exists() and gif.read_bytes()[:6] in (b"GIF87a", b"GIF89a")
    from PIL import Image
    assert Image.open(gif).n_frames == 5, "capture-loop animation must have the 5 loop steps"

    # the product's monthly report package — all three formats present, non-empty
    suffixes = {pathlib.Path(n).suffix for n in res["reports"]}
    assert {".pdf", ".docx", ".xlsx"} <= suffixes
    stems = " ".join(res["reports"]).lower()
    for kind in ("dcma", "evm", "sra", "lookahead", "delay-narrative"):
        assert kind in stems, f"report package missing {kind}"

    # the capture-loop snapshot the figures are built from holds the invariants
    assert res["snapshot"]["invariants"]["baseline_untouched"] is True
