# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Canonical (byte-stable) serialization for baseline snapshots (ADR 0001).

A BaselineVersion snapshot must re-serialize to identical bytes so an approved baseline can be
hashed/compared deterministically for audit. We sort keys and use compact separators, so the
encoding is independent of dict insertion order.
"""
from __future__ import annotations

import json
from typing import Any


def canonical_bytes(payload: Any) -> bytes:
    """Deterministic UTF-8 JSON encoding of a JSON-compatible payload.

    Stable under parse -> re-serialize, so ``canonical_bytes(json.loads(canonical_bytes(p))) ==
    canonical_bytes(p)`` for any JSON-compatible ``p``.
    """
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
