# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""App-level logical backup / restore (A8, ADR 0002).

A portable, FK-ordered dump of every canonical table to a durable artifact, and a restore that wipes +
reinserts it exactly. Generic over `Base.metadata` (no per-table code), so new tables are covered
automatically. This is the CI-tested backup→wipe→restore round-trip; production also runs `pg_dump` to
object storage (`deploy/backup.sh`), the standard ops tool.
"""
from __future__ import annotations

# Trust boundary (bandit B403/B301): the backup artifact is an OPERATOR-PRODUCED, operator-controlled file
# (written by dump() to durable storage the operator owns), restored only by a deliberate ops action — never
# parsed from an untrusted/network source. pickle is used solely because it round-trips UUID/datetime/
# Decimal/JSONB exactly; production's primary path is pg_dump (deploy/backup.sh). Restoring a foreign/
# tampered artifact is out of the threat model, the same as trusting a pg_dump file.
import pickle  # nosec B403

from sqlalchemy import delete, insert, select

from . import models as _models  # noqa: F401  -- REQUIRED: registers every mapper on Base.metadata so a
from .db import Base             # standalone `import scheduling_platform.backup` dumps ALL tables, not 0.

# Bump if the artifact layout ever changes (so restore can refuse an incompatible dump).
_FORMAT = 1


def _self_ref_columns(table) -> list:
    """Local column names whose FK points back at the SAME table (e.g. wbs_node.parent_id)."""
    return [fk.parent.name for fk in table.foreign_keys if fk.column.table is table]


def _order_rows(table, rows: list) -> list:
    """Order rows so a self-referential parent is inserted before its children (else a non-deferred
    self-FK rejects the child). Topological sort over the self-FK; cycle-safe (falls back to input order)."""
    self_cols = _self_ref_columns(table)
    if not self_cols or len(rows) < 2:
        return rows
    pk = list(table.primary_key.columns)[0].name
    by_id = {r[pk]: r for r in rows}
    ordered, placed, visiting = [], set(), set()

    def visit(r):
        rid = r[pk]
        if rid in placed or rid in visiting:
            return                                    # already placed, or a cycle — don't recurse
        visiting.add(rid)
        for col in self_cols:
            parent = r.get(col)
            if parent is not None and parent in by_id:
                visit(by_id[parent])
        visiting.discard(rid)
        placed.add(rid)
        ordered.append(r)

    for r in rows:
        visit(r)
    return ordered


def dump(engine) -> dict:
    """Read every canonical table (FK / topological order) into a serializable snapshot."""
    if not Base.metadata.sorted_tables:               # guard: an empty backup must never look successful
        raise RuntimeError("no tables registered on Base.metadata — refusing to write an empty backup")
    tables = {}
    with engine.connect() as conn:
        for table in Base.metadata.sorted_tables:
            tables[table.name] = [dict(row._mapping) for row in conn.execute(select(table))]
    return {"format": _FORMAT, "tables": tables}


def restore_snapshot(engine, snapshot: dict) -> None:
    """Wipe (reverse FK order) then reinsert the snapshot (FK order; self-ref rows parents-first) in one txn."""
    if snapshot.get("format") != _FORMAT:
        raise ValueError(f"unsupported backup format: {snapshot.get('format')!r}")
    tables = snapshot["tables"]
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(delete(table))
        for table in Base.metadata.sorted_tables:
            rows = tables.get(table.name) or []
            if rows:
                conn.execute(insert(table), _order_rows(table, rows))


def backup(engine, path) -> None:
    """Dump to a durable artifact at `path` (pickle round-trips UUID/datetime/Decimal/JSONB exactly)."""
    with open(path, "wb") as fh:
        pickle.dump(dump(engine), fh, protocol=pickle.HIGHEST_PROTOCOL)


def restore(engine, path) -> None:
    """Restore from the artifact at `path` (wipe + reinsert)."""
    with open(path, "rb") as fh:
        # operator-trusted artifact — see the trust-boundary note at the top of this module
        restore_snapshot(engine, pickle.load(fh))  # nosec B301
