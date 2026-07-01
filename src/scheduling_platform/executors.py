# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Job executors for the served path (Phase A3+).

A job executor is a callable `(kind, payload) -> dict` run by the queue worker (ADR 0012). This module
provides the **real** import executor: it reads a schedule file via the verified MPXJ importer and
persists the canonical project to the store (ADR 0002) — no stub on the import path. Forecast / scenario /
narrative real executors are wired in their own phases.

Security: the import `uri` is a server-supplied path, so it is **contained** to a configured
`import_root` — a traversal outside that root is refused (no arbitrary server-side file read). Real
uploads land inside that root via object storage in A6.
"""
from __future__ import annotations

import pathlib

from . import importer


def import_executor(store, *, import_root):
    """Build the import job executor bound to `store`, restricted to files under `import_root`.

    For kind=="import" it imports `payload["uri"]` (which must resolve INSIDE `import_root`) through MPXJ
    and persists the project; the result carries provenance + the new id. A uri that escapes the root is
    refused with PermissionError (path-traversal / arbitrary-file-read guard)."""
    root = pathlib.Path(import_root).resolve()

    def _execute(kind, payload):
        if kind != "import":
            raise ValueError(f"import_executor handles only 'import' jobs, not {kind!r}")
        uri = payload.get("uri")
        if not uri:
            raise ValueError("import job requires a 'uri' to the schedule file")
        candidate = pathlib.Path(uri).resolve()
        if not candidate.is_relative_to(root):
            raise PermissionError(f"import uri escapes the allowed import root: {uri}")
        project = importer.import_schedule(candidate)   # real MPXJ read (org.mpxj via JPype)
        project.tenant_id = payload.get("tenant")        # bind to the submitter's tenant (A4b isolation)
        store.add_project(project)                       # persist the canonical graph (ADR 0002)
        # Provenance: the imported project is auditable by its own id (A7a), attributed to the submitter.
        if hasattr(store, "record_audit"):
            store.record_audit(actor=payload.get("actor"), tenant=payload.get("tenant"),
                               action="import.complete", entity_type="project",
                               entity_id=str(project.id), detail={"uri": str(candidate)})
        return {
            "project_id": str(project.id),
            "activities": len(project.activities),
            "provenance": {"engine": "mpxj", "source": "import", "uri": str(candidate)},
        }

    return _execute
