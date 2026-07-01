# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Domain errors that encode non-negotiable invariants (see ADR 0001)."""
from __future__ import annotations


class BaselineImmutableError(Exception):
    """Raised when code attempts to mutate an approved BaselineVersion (ADR 0001).

    Re-baselining is a separate, explicit, logged, multi-approval action — never a plain
    attribute update.
    """


class ScheduleCycleError(Exception):
    """Raised when adding a relationship would create a cycle in the activity network.

    The schedule network must remain a DAG; cycles can never be committed.
    """
