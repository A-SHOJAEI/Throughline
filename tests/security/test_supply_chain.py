"""D1 — supply-chain security: a valid committed CycloneDX SBOM, a wired CI scanning lane (pip-audit /
pnpm audit / CycloneDX / trivy), the scanners declared as an installable extra, and an explicit (not
blanket) pnpm build-script allow-list. The live "0 known vulns" verdict is enforced by the CI scanners on
every push (advisory DBs move), not frozen into a unit test."""
from __future__ import annotations

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SBOM = ROOT / "docs" / "security" / "sbom-python.cdx.json"
WORKFLOW = ROOT / ".github" / "workflows" / "security.yml"
PNPM_WS = ROOT / "ui" / "pnpm-workspace.yaml"


def test_python_sbom_is_valid_cyclonedx():
    assert SBOM.exists(), "docs/security/sbom-python.cdx.json must be committed"
    bom = json.loads(SBOM.read_text(encoding="utf-8"))
    assert bom.get("bomFormat") == "CycloneDX"
    assert str(bom.get("specVersion", "")).startswith("1."), "a CycloneDX 1.x SBOM"
    comps = bom.get("components", [])
    assert comps, "the SBOM lists components"
    names = {c.get("name", "").lower() for c in comps}
    # first-party runtime deps must appear (proves it is THIS project's SBOM, not an empty/template doc)
    for pkg in ("fastapi", "sqlalchemy", "pydantic"):
        assert pkg in names, f"SBOM missing first-party dependency {pkg}"


def test_security_ci_lane_invokes_all_scanners():
    assert WORKFLOW.exists(), "the supply-chain CI lane must exist"
    text = WORKFLOW.read_text(encoding="utf-8").lower()
    for tool in ("pip-audit", "pnpm audit", "cyclonedx", "trivy"):
        assert tool in text, f"security.yml must invoke {tool}"
    assert "dockerfile" in text, "trivy must scan the container image(s)"


def test_scanners_declared_as_extra():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    # the [project.optional-dependencies] `security` group must pin the scanners for reproducible CI installs
    assert "pip-audit" in pyproject and "cyclonedx-bom" in pyproject


def test_pip_audit_invocation_is_gating_not_never_green():
    """Regression lock (falsification finding): --strict fails on the editable root on EVERY run, so the
    Python lane could never go green. The audit must use --skip-editable, never --strict."""
    for path in (WORKFLOW, ROOT / "Makefile"):
        # inspect only actual invocation lines (skip comments, which may legitimately mention --strict)
        invocations = [ln for ln in path.read_text(encoding="utf-8").splitlines()
                       if ("pip-audit" in ln or "pip_audit" in ln)
                       and not ln.strip().startswith("#") and "name:" not in ln]
        assert invocations, f"{path.name}: expected a pip-audit invocation"
        for ln in invocations:
            assert "--skip-editable" in ln, f"{path.name}: pip-audit must use --skip-editable: {ln.strip()}"
            assert "--strict" not in ln, f"{path.name}: pip-audit --strict is never-green (editable root)"


def test_ci_audits_the_shipped_runtime_not_just_scanners():
    """Regression lock: the python-deps job must install the shipped runtime extras so pip-audit covers
    fastapi/pyjwt/mpxj/… — not only the scanners (.[security])."""
    text = WORKFLOW.read_text(encoding="utf-8")
    install = next((ln for ln in text.splitlines() if "pip install -e" in ln and "security" in ln), "")
    assert install, "security.yml must pip install the project with extras"
    for extra in ("import", "optimize", "api", "reports"):
        assert extra in install, f"the audited install must include the {extra} extra (shipped runtime)"


def test_torch_pinned_above_known_cves():
    """Regression lock: torch <=2.6.0 has 15 known CVEs; the capture-ml floor must be >=2.7.1."""
    import re
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'"torch>=(\d+)\.(\d+)(?:\.(\d+))?"', pyproject)
    assert m, "torch must carry an explicit lower-bound version pin"
    major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    assert (major, minor, patch) >= (2, 7, 1), f"torch floor {m.group(0)} must be >=2.7.1 (CVE-clear)"


def test_pnpm_build_allowlist_is_explicit_not_blanket():
    assert PNPM_WS.exists(), "ui/pnpm-workspace.yaml must pin the build-script allow-list"
    text = PNPM_WS.read_text(encoding="utf-8")
    assert "allowBuilds" in text
    assert "esbuild" in text and "msw" in text
    # no blanket allow-all (pnpm's dangerous escape hatch) — install scripts stay gated
    assert "dangerouslyAllowAllBuilds" not in text and "*: true" not in text
