# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Tri-state element-credit constants — the shared, DEPENDENCY-LIGHT vocabulary of a capture detection.

These live in their own module (no open3d / numpy / torch) so the forecast lane (`rework`, `reforecast`)
can reason about a detection's state without importing the geometric capture stack (ADR 0004 — the engine
stays installable without the opt-in `capture` extra). `capture` re-exports these names, so
`capture.INSTALLED_DEFECTIVE` etc. remain the public API.
"""
from __future__ import annotations

NOT_DETECTED = "not-detected"
VISIBLE_INSTALLED = "visible-installed"          # geometric presence, class confirmed, no QC yet
VERIFIED_ACCEPTABLE = "verified-acceptable"      # within tolerance
INSTALLED_DEFECTIVE = "installed-but-defective"  # deviation > tolerance OR a flagged defect → reduced credit
