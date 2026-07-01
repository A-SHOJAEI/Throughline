# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Phase E — release-hygiene gate: the OSS artifacts exist, carry the honesty rules (no overclaiming),
SPDX headers cover the source, the demo seed works, and the CI/release lanes are wired. Pure presence/content
checks (no behavior to falsify beyond the seed)."""
from __future__ import annotations

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _read(rel):
    p = ROOT / rel
    assert p.exists(), f"{rel} must exist for release"
    return p.read_text(encoding="utf-8")


def test_license_is_polyform_nc_and_notice_present():
    lic = _read("LICENSE")
    assert "PolyForm Noncommercial License 1.0.0" in lic
    assert "shojaei@vt.edu" in lic                        # commercial use is by-contact, stated in the license
    notice = _read("NOTICE")
    assert "PolyForm" in notice and "MPXJ" in notice and "LGPL" in notice  # NC + the MPXJ arm's-length boundary
    assert "shojaei@vt.edu" in notice
    assert 'license = "PolyForm-Noncommercial-1.0.0"' in _read("pyproject.toml")


def test_spdx_headers_cover_the_source():
    missing = [str(p.relative_to(ROOT)) for p in (ROOT / "src" / "scheduling_platform").rglob("*.py")
               if "__pycache__" not in str(p) and "SPDX-License-Identifier" not in p.read_text(encoding="utf-8")]
    assert not missing, f"source files missing an SPDX header: {missing[:5]}"


def test_readme_carries_the_honesty_rules():
    r = _read("README.md").lower()
    assert "honest" in r and "decision-support" in r
    assert "0.2459" in r and "baseline" in r          # the synthetic-baseline disclosure
    assert "up to x%" in r                            # the explicit "no vendor up-to-X% claim" rule
    assert "polyform" in r and "noncommercial" in r   # the noncommercial-license disclosure


def test_community_and_docs_artifacts_present():
    for f in ("CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "SECURITY.md", "ROADMAP.md", "CHANGELOG.md",
              "mkdocs.yml", "docs/index.md", "docs/getting-started.md", "docs/honesty.md",
              ".github/ISSUE_TEMPLATE/bug_report.md", ".github/PULL_REQUEST_TEMPLATE.md"):
        _read(f)


def test_ci_release_and_demo_wired():
    wf = ROOT / ".github" / "workflows"
    for f in ("ci.yml", "security.yml", "reproducibility.yml", "codeql.yml", "release.yml"):
        assert (wf / f).exists(), f"workflow {f} missing"
    assert "docker compose" in _read("docs/getting-started.md").lower()
    assert "seed" in _read("docker-compose.yml")      # the one-command demo seeds a sample


def test_demo_seed_creates_a_project_and_is_idempotent():
    from scheduling_platform.api import InMemoryStore
    spec = importlib.util.spec_from_file_location("seed_demo", ROOT / "scripts" / "seed_demo.py")
    seed_demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed_demo)
    store = InMemoryStore()
    pid = seed_demo.seed(store)
    assert pid is not None and any(p.name == seed_demo.DEMO_NAME for p in store.projects.values())
    assert seed_demo.seed(store) is None              # idempotent — no duplicate demo project


def test_release_readiness_report_exists_and_flags_go_ahead():
    rr = _read("docs/reports/RELEASE-READINESS.md").lower()
    assert "stop" in rr or "go-ahead" in rr           # must require explicit go-ahead before a public push
    assert "e2" in rr                                 # the remaining irreversible step is named
