"""V3 — atheris (libFuzzer) raw-byte fuzz targets for the parsers.

atheris is **Linux-only** (it builds against libFuzzer/Clang and does not build on Windows), so this runs on
the GPU/CI Linux lane — see BLOCKERS.md. Hypothesis (tests/fuzz/test_fuzz_guardrails.py) carries the
cross-platform logic-guardrail fuzzing; atheris adds coverage-guided raw-byte fuzzing of the binary/text
parsing surfaces, where libFuzzer's instrumentation finds crash inputs Hypothesis' structured strategies
would not reach.

Run on Linux:  python -m pip install atheris  &&  python tests/fuzz/atheris_targets.py -runs=200000
The contract: the parsers must raise a clean, typed error on malformed input — never hang, segfault, or
leak an unhandled internal exception.
"""
from __future__ import annotations

import sys
import tempfile

try:
    import atheris
except ImportError:  # pragma: no cover - Linux-lane only
    atheris = None


def _fuzz_psplib(data: bytes) -> None:
    """Feed arbitrary bytes to the PSPLIB (.sm) parser; only clean parse errors are acceptable."""
    from scheduling_platform import rcpsp
    with tempfile.NamedTemporaryFile(suffix=".sm", delete=True) as fh:
        fh.write(data)
        fh.flush()
        try:
            rcpsp.parse_psplib(fh.name)
        except (ValueError, KeyError, IndexError, OSError):
            pass  # a clean, typed parse error is the correct outcome for garbage input


def _fuzz_llm_parse(data: bytes) -> None:
    """The vLLM output parser must degrade to an empty/partial draft on any input — never raise."""
    from scheduling_platform import llm
    text = data.decode("utf-8", errors="replace")
    d = llm._parse(text)
    assert hasattr(d, "answer") and isinstance(d.claims, tuple)


def _one(data: bytes) -> None:
    fdp = atheris.FuzzedDataProvider(data)
    which = fdp.ConsumeIntInRange(0, 1)
    payload = fdp.ConsumeBytes(fdp.remaining_bytes())
    (_fuzz_psplib if which == 0 else _fuzz_llm_parse)(payload)


def main() -> None:  # pragma: no cover - Linux-lane only
    if atheris is None:
        raise SystemExit("atheris is Linux-only; run this target on the GPU/CI Linux lane (see BLOCKERS.md).")
    atheris.Setup(sys.argv, _one)
    atheris.Fuzz()


if __name__ == "__main__":  # pragma: no cover
    main()
