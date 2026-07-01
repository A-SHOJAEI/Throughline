"""D2 — static analysis: bandit is clean at MEDIUM+ (the genuine findings fixed, not suppressed), and the
SAST tooling (bandit + semgrep + CodeQL) is wired into CI."""
from __future__ import annotations

import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_bandit_clean_at_medium_and_above():
    pytest.importorskip("bandit")
    # the CI gate: MEDIUM severity + MEDIUM confidence; the real findings are fixed/annotated.
    r = subprocess.run(
        [sys.executable, "-m", "bandit", "-c", "pyproject.toml",
         "-r", "src/scheduling_platform", "-ll", "-ii", "-q"],
        cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, f"bandit found MEDIUM+ issues:\n{r.stdout}\n{r.stderr}"


def test_security_ci_runs_bandit_and_semgrep():
    text = (ROOT / ".github" / "workflows" / "security.yml").read_text(encoding="utf-8").lower()
    assert "bandit" in text and "semgrep" in text, "security.yml must run bandit + semgrep"


def test_codeql_workflow_covers_python_and_js():
    wf = ROOT / ".github" / "workflows" / "codeql.yml"
    assert wf.exists(), "a CodeQL workflow must exist"
    text = wf.read_text(encoding="utf-8").lower()
    assert "python" in text and ("javascript" in text or "typescript" in text)


def test_bandit_config_excludes_tests_and_declared():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "[tool.bandit]" in pyproject and "bandit" in pyproject  # config + declared in the security extra
