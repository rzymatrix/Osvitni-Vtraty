---
status: Accepted
owner: "Idea owner (МАН research supervisor)"
reviewers: []
updated_at: "2026-12-09"
feature_size: "n/a (foundation)"
ticket: ""
---

# 0003 — Organize code as domain modules with a pure, I/O-free loss-calculation core

- **Status:** Accepted
- **Date:** 2026-12-09
- **Deciders:** idea owner (with their student), survey foundation session

## Context

The project has a small set of clear concerns: region catalogue, alert history (two sources),
timetable parsing, loss calculation, and the web UI. The loss calculation is the scientific result of
the МАН paper, so it must be easy to test and to explain independently of Flask and the database.

## Decision drivers

- Correctness and testability of the overlap-minutes rule (idea-brief §2).
- Two alert sources must plug in without touching the calculation (idea-brief §6 risk 2).
- Small team, tight deadline: no heavy architecture ceremony.

## Considered options

1. **One package `osvitni/` with domain sub-packages (regions, alerts, timetable, losses, web); light layers `model` / `repo` / `service` / entry point; `losses/overlap.py` and `timetable/parse.py` pure.**
2. **Full hexagonal (ports/adapters per module)** — clean, but too much ceremony for this size.
3. **Flat `app.py` + `models.py`** — fastest to start, but mixes SQL, HTTP and the research math.

## Decision outcome

**Chosen:** Option 1. Dependencies point inward: `web`/`cli` → `service` → `repo` + pure
functions. The UI is Jinja2 + Pico.css (classless) + Chart.js, vendored in
`osvitni/web/static/vendor/` — chosen for a minimal, stylish look with no build step and interactive
charts (exportable as PNG for the paper).

## Consequences

**Positive**
- The overlap calculation is unit-tested with plain data and can be quoted in the paper.
- A new alert source is a new file in `osvitni/alerts/sources/` + a CLI command.

**Negative**
- Slightly more files than a flat app for a small project.

**Neutral**
- Pico.css/Chart.js are easy to swap later; only templates and `static/` change.

## Links

- Idea brief: [[../idea-brief.md]] §2, §6
- Architecture map: [[../architecture-map.md]] §Module inventory, §Frontend / UI foundation
- Related ADR: [[0001-use-python-flask-server-rendered-web-app]], [[0002-store-alert-history-in-sqlite-with-plain-sql]]
