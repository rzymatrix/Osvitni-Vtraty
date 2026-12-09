---
status: Accepted
owner: "Idea owner (МАН research supervisor)"
reviewers: []
updated_at: "2026-12-09"
feature_size: "n/a (foundation)"
ticket: ""
---

# 0002 — Store alert history in SQLite via plain SQL, UTC timestamps, and up/down SQL migrations

- **Status:** Accepted
- **Date:** 2026-12-09
- **Deciders:** idea owner (with their student), survey foundation session

## Context

The site needs a database of alert history (archive from September 2026 plus daily alerts.in.ua
collection). Writes come from one importer/collector at a time; reads come from the web pages. The
loss calculation compares local school lesson times with alert intervals, so time handling is a
correctness concern for the research.

## Decision drivers

- Zero extra infrastructure for the 2026-12-11 local version (owner chose SQLite, 2026-12-09).
- Single writer (CLI import / daily cron), read-mostly web traffic.
- The method must be explainable in the МАН paper — transparent SQL over hidden ORM behaviour.
- Correct overlap across the DST switch (Europe/Kyiv changes offset in October).

## Considered options

1. **SQLite + stdlib `sqlite3` + plain SQL + tiny custom up/down migration runner** — no dependencies.
2. **SQLite + SQLAlchemy ORM + Alembic migrations** — richer tooling, more to learn and configure.
3. **PostgreSQL** — strongest concurrency, but a server to install locally and run in production.

## Decision outcome

**Chosen:** Option 1. Migrations are `migrations/NNNN_name.up.sql` + `.down.sql`, applied by
`flask db upgrade` and reverted by `flask db downgrade`, tracked in `schema_migrations`. All
timestamps are stored as UTC ISO-8601 `TEXT`; lesson wall-clock times are converted from
`Europe/Kyiv` with `zoneinfo` before any overlap math. External records are deduplicated by a natural
unique key (`UNIQUE(source, source_id)`); surrogate keys are `INTEGER PRIMARY KEY`.

## Consequences

**Positive**
- The DB is one file: easy to back up, copy to the server, or hand to the student for analysis.
- Plain SQL is citable in the paper; the migration pairs match what `/sdd:data-model` generates.
- UTC storage removes DST ambiguity from stored data.

**Negative**
- SQLite allows one writer at a time; a second concurrent writer would need WAL mode / retries.
- The custom migration runner is ours to maintain (~40 lines, tested by the smoke test).

**Neutral**
- Moving to PostgreSQL later is possible: SQL is plain and isolated in `repo.py` files, but it is a migration project.

## Links

- Idea brief: [[../idea-brief.md]] §2 (loss rule), §6
- Architecture map: [[../architecture-map.md]] §Datastores, §Conventions (Time, Migrations)
- Related ADR: [[0001-use-python-flask-server-rendered-web-app]]
