# Throughline — developer + validation targets.
# `make validate` regenerates the reproducible public-data EVIDENCE report and runs the functional suite;
# it is the §V "the machine is the test team" gate. PY points at the project venv.
PY ?= ./.venv/Scripts/python.exe

.PHONY: validate evidence reproducibility test lint security

## security: D1 supply-chain — audit Python deps for CVEs + regenerate the CycloneDX SBOM (pnpm audit + trivy run in CI).
# --skip-editable: the editable root isn't on PyPI; --strict would fail on it regardless of vulns. Skips are
# printed (not hidden); a real CVE still exits non-zero. torch (+cuXXX local tag) is GPU-only and pinned to a
# patched floor in the capture-ml extra (audited on the GPU lane).
security:
	$(PY) -m pip_audit --skip-editable --progress-spinner off
	$(PY) -m cyclonedx_py environment .venv --pyproject pyproject.toml --output-reproducible --output-format JSON -o docs/security/sbom-python.cdx.json

## evidence: regenerate docs/reports/EVIDENCE.md from the engine + committed fixtures (deterministic).
evidence:
	$(PY) scripts/build_evidence.py

## reproducibility: verify the model manifest — pinned metrics, non-regression floors, weight checksums, cards.
reproducibility:
	$(PY) scripts/reproducibility.py

## validate: the reproducible quality gate — EVIDENCE report + reproducibility manifest + the suite.
validate: evidence reproducibility
	$(PY) -m pytest -m "not benchmark and not slow" -p no:faulthandler

## test: the functional suite (excludes wall-clock benchmarks + the slow GPU/data lane).
test:
	$(PY) -m pytest -m "not benchmark and not slow" -p no:faulthandler

## lint: ruff over the source + tests.
lint:
	$(PY) -m ruff check src tests scripts
