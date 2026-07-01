# Component: Real MPXJ Import Behind the Job (Phase A3)

## Purpose
Wire the verified `org.mpxj` importer (the engine is already covered by `tests/import/`) into the served,
**queued + persisted** path so a real P6/MSP file flows: upload-URI → import job → MPXJ read → canonical
model → **persisted** in Postgres → visible via the API. No stub executor on the import path.

## Locked decisions that apply
ADR 0002 (Postgres system of record), the MPXJ import decision (org.mpxj via JPype + a JRE 17), ADR 0012
(jobs run on the durable queue). No conflict.

## Behavior / interface
- **`executors.import_executor(store)`** → a job executor callable `(kind, payload) -> dict`. For
  `kind == "import"`: `project = importer.import_schedule(payload["uri"])`; `store.add_project(project)`;
  return `{"project_id", "activities", "provenance": {"engine": "mpxj", "source": "import"}}`. Other kinds
  are out of scope here (forecast/scenario/narrative real executors are wired in their phases); the import
  executor handles the import kind only.
- **`ImportIn.uri`** — the server-side path / object-store URI of the uploaded schedule file (the
  multipart upload → object storage itself is A6; A3 imports from a resolvable URI). `POST /imports`
  enqueues an `import` job carrying the uri; a worker runs `import_executor`, which imports + persists.
- The result is readable: `GET /projects/{id}` + `/activities` return the imported, persisted schedule.

## Tests to write FIRST (real MPXJ + real Postgres)
- **end-to-end real XER:** `POST /imports {uri: <committed engineering-community-primavera-sample.xer>}`
  on an app backed by `SqlAlchemyStore` → the job succeeds → its result names `engine: "mpxj"` and a
  positive activity count → `GET /projects/{id}/activities` returns that many → the project **survives a
  restart** (a fresh engine reads it). No stub: the real MPXJ JVM path runs end-to-end.
- (Optional/opt-in) the same against the committed `.mpp` / P6-XML, exercising the other MPXJ readers.

## Definition of done
A real committed P6 XER imports through the served `POST /imports` job and persists in Postgres, readable
via the API and surviving a process restart; the import executor uses the real MPXJ importer (no stub);
the existing `tests/import` fidelity suite stays green. Coverage ≥90% on the new executor module.
The upload→object-storage mechanism and forecast/scenario real executors are sequenced (A6 / their phases).
