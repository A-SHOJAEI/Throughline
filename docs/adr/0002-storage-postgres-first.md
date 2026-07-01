# ADR 0002: Storage — PostgreSQL-first, no graph DB at MVP

Status: Accepted

## Context
The reports disagreed: one argued for a native graph DB (Neo4j/Neptune) as the primary
store; another argued for PostgreSQL + recursive CTEs and no graph DB at MVP. The binding
requirements here are transactional integrity, time-travel/versioning, and audit across
schedule + cost + progress + document domains.

## Decision
**PostgreSQL is the system of record** (SQLAlchemy + Alembic). The activity network is
loaded into an **in-memory graph** (custom adjacency + NetworkX helpers) for CPM/optimization
— the forward/backward pass is O(V+E) and trivially fast at these scales, so it does not
need a graph database. Supporting stores: TimescaleDB (progress time-series, forecast
snapshots), pgvector (RAG embeddings), object storage (schedule files, IFC, point clouds).

## Rationale
Relational stores make transactional integrity, time-travel, and cross-domain audit far
easier — exactly the claims-grade requirements. CPM traversal does not justify a graph DB.

## Consequences
- Specialist stores are projections; the relational store is truth.
- Graph traversal lives in code, not in the database.

## Revisit trigger
Only if portfolio rollups exceed ~1M aggregated activities and CTE traversal becomes a
bottleneck — then evaluate a graph DB for the portfolio projection only.
