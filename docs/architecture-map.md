---
status: current
mode: greenfield-bootstrap   # current (brownfield scan) | greenfield-bootstrap (target foundation)
updated_at: "2026-12-09"
reflects_commit: "034452a"
# machine-readable keys — here they encode the DECIDED toolchain (greenfield); "" = not decided.
language: "python 3.12"
build_cmd: "pip install -e \".[dev]\""
test_cmd: "pytest"
lint_cmd: "ruff check . && ruff format --check ."
migration_tool: "custom flask db command (migrations/NNNN_name.up.sql + .down.sql)"
frontend: "jinja2 + pico.css + chart.js (vendored, no build step)"
---

# Architecture map — osvitni-vtraty

> **Greenfield foundation.** This map describes the **target baseline** fixed by `survey` on
> 2026-12-09 (what `scaffold` is about to materialize), not code that exists yet. After `scaffold`
> runs, the paths below become real; refresh with `survey` once features land.
> Product intent: `docs/idea-brief.md`. Foundational decisions: `docs/adr/0001`–`0003`.

## Stack

- Language / runtime: Python 3.12 (`pyproject.toml`, `requires-python = ">=3.12"`) — ADR-0001
- Web framework: Flask 3.x, app-factory pattern (`osvitni/__init__.py:create_app`) — ADR-0001
- Templates / UI: Jinja2 server-rendered pages + Pico.css + Chart.js, both vendored under
  `osvitni/web/static/vendor/` (no npm, no build step) — ADR-0003
- Datastore: SQLite (stdlib `sqlite3`, plain SQL, no ORM) — ADR-0002
- HTTP client (alerts.in.ua, archive download): `httpx`
- Config: environment variables, loaded from a git-ignored `.env` via `python-dotenv`
  (`ALERTS_IN_UA_TOKEN`, `DATABASE_PATH`, `SECRET_KEY`)
- Build / test / lint:
  - setup: `python -m venv .venv` → `pip install -e ".[dev]"`
  - run: `flask --app osvitni run --debug`
  - test: `pytest` · lint: `ruff check .` · format check: `ruff format --check .`
- Deployment (step 2, not decided in detail): the same app behind `gunicorn` + a reverse proxy on
  the rented server; `flask collect-alerts` scheduled by cron.

## C4 — system as it is

Target baseline (step 1 = local, archive data; step 2 adds the alerts.in.ua collector + server).

```mermaid
C4Container
    title Target containers — osvitni-vtraty
    Person(user, "School user", "Teacher, admin, student or parent; picks oblast and raion, uploads timetable")
    Person(operator, "Operator", "Owner; runs imports and the daily collector")
    System_Ext(archive, "Air-raid sirens archive", "Vadimkin/ukrainian-air-raid-sirens-dataset CSV on GitHub")
    System_Ext(alertsapi, "alerts.in.ua API", "Live alerts, about 1 month of history, token required")
    Container_Boundary(app, "osvitni-vtraty") {
        Container(web, "Web UI", "Flask + Jinja2 + Pico.css + Chart.js", "Region picker, timetable upload, loss report and charts")
        Container(cli, "Data CLI", "Flask CLI commands", "flask db upgrade, import-archive, collect-alerts")
        Container(core, "Domain core", "Python package osvitni", "regions, alerts, timetable, losses: overlap minutes per lesson and subject")
        ContainerDb(db, "Alert history DB", "SQLite file", "regions, alerts (UTC), schema_migrations")
    }
    Rel(user, web, "Uses", "HTTPS")
    Rel(operator, cli, "Runs", "shell or cron")
    Rel(web, core, "Calls", "Python")
    Rel(cli, core, "Calls", "Python")
    Rel(core, db, "Reads and writes", "sqlite3")
    Rel(cli, archive, "Downloads CSV", "HTTPS")
    Rel(cli, alertsapi, "Polls alerts, token server-side only", "HTTPS")
```

## Module inventory

Target layout (single Python package `osvitni/`, one sub-package per domain module). Layer files per
module: `model.py` (dataclasses, no I/O) · `repo.py` (SQL only) · `service.py` (orchestration) ·
`cli.py` / `routes.py` (entry points). A module only has the layers it needs.

| Module | Path | Layers | Wired at | Responsibility |
|---|---|---|---|---|
| app factory | `osvitni/__init__.py` | — | `create_app()` | builds the Flask app, loads config, registers blueprints, CLI groups, error handlers, DB teardown |
| config | `osvitni/config.py` | — | `create_app()` | env-driven settings (`DATABASE_PATH`, `ALERTS_IN_UA_TOKEN`, `SECRET_KEY`) |
| db | `osvitni/db.py`, `osvitni/migrate.py` | infra | `create_app()` (teardown + `flask db` CLI group) | per-request `sqlite3` connection (`row_factory=sqlite3.Row`, `foreign_keys=ON`), migration runner |
| errors | `osvitni/errors.py` | — | `create_app()` (error handlers) | `AppError` hierarchy + HTML / JSON error rendering |
| regions | `osvitni/regions/` | model, repo, service | used by web + alerts | oblast → raion catalogue (alerts.in.ua UIDs) and mapping of archive region names to them |
| alerts | `osvitni/alerts/` | model, repo, service, sources/, cli | CLI group `import-archive`, `collect-alerts` | alert history: archive CSV importer (step 1), alerts.in.ua collector (step 2), dedup + storage |
| timetable | `osvitni/timetable/` | model, parse | used by web | parse an uploaded school timetable into lessons (subject, weekday, start, end); format decided in `specify` |
| losses | `osvitni/losses/` | model, overlap (pure), service | used by web | overlap minutes between lessons and alerts; aggregates per lesson / subject / period. The research core |
| web | `osvitni/web/` | routes, templates/, static/ | blueprint registered in `create_app()` | pages + small JSON endpoints feeding Chart.js |

## Conventions (cited — the rules a new feature must match)

Greenfield: each rule cites the file that will hold its canonical example once `scaffold` runs.

- **Module wiring / registration:** every module exposes plain functions; entry points are a Flask
  blueprint (`osvitni/web/routes.py`) or a CLI group (`osvitni/alerts/cli.py`), both registered in
  `create_app()` (`osvitni/__init__.py`). No module-level app or DB globals.
- **Dependency direction:** `web` / `cli` → `service` → `repo` + pure functions. `losses/overlap.py`
  and `timetable/parse.py` are pure (no Flask, no DB, no clock) so they are unit-testable and
  citable in the МАН paper.
- **Error handling:** raise `AppError` subclasses (`ValidationError` 400, `NotFound` 404,
  `UpstreamError` 502) from `osvitni/errors.py`; one handler renders HTML pages with a Ukrainian
  message, and `/api/*` routes get the envelope `{"error": {"code": "...", "message": "..."}}`.
  Never leak tracebacks or the API token in responses or logs.
- **IDs:** SQLite `INTEGER PRIMARY KEY` surrogate keys; external records are deduplicated with a
  natural `UNIQUE(source, source_id)` (alerts) or the upstream UID (regions). — `migrations/`
- **Time:** all timestamps stored as UTC ISO-8601 `TEXT` (`2026-09-01T06:30:00Z`); lesson times are
  local `Europe/Kyiv` wall-clock and converted with `zoneinfo` before overlap math. Overlap math
  works in UTC `datetime`s only. — `osvitni/losses/overlap.py`
- **Persistence / DB access:** SQL lives only in `repo.py` files, parameterized (`?`) queries, rows
  returned as dataclasses from `model.py`. Connection via `osvitni.db.get_db()`. — `osvitni/db.py`
- **Migrations:** `migrations/NNNN_snake_name.up.sql` + matching `.down.sql`, applied in order by
  `flask db upgrade` / reverted by `flask db downgrade`, tracked in table `schema_migrations`. New
  migrations are staged by `data-model` under `docs/features/<slug>/migrations/` and promoted here by
  `implement`. — `osvitni/migrate.py`
- **Tests:** `pytest`; `tests/unit/` for pure functions (overlap, parsing) with table-driven cases;
  `tests/integration/` use the `app` / `client` fixtures from `tests/conftest.py` with a temporary
  SQLite file migrated per test session. Smoke test: `tests/integration/test_smoke.py`.
- **Inter-module communication:** direct Python function calls through `service.py`; no events, no
  internal HTTP.
- **Secrets:** `ALERTS_IN_UA_TOKEN` is read only by `osvitni/alerts/sources/alerts_in_ua.py` on the
  server; it never reaches templates, JS or JSON responses (alerts.in.ua rule, idea-brief §5).
- **Language:** code, identifiers, commit messages in English; all user-facing UI text in Ukrainian.
- **Lint / format:** `ruff` (lint + formatter) configured in `pyproject.toml`; line length 100.
- **UI / styling:** Pico.css classless styling on semantic HTML; Chart.js for charts fed by JSON
  from `/api/*`. — `osvitni/web/templates/base.html` (detail in §Frontend / UI foundation)

## Datastores

| Store | Engine | Accessed via | Notes |
|---|---|---|---|
| Alert history DB | SQLite 3 (file at `DATABASE_PATH`, default `instance/osvitni.sqlite3`, git-ignored) | `osvitni/db.py` + per-module `repo.py` | single writer (CLI import / daily collector); web is read-mostly. Baseline tables: `schema_migrations`; feature tables (`regions`, `alerts`, …) come from `data-model` |

## Frontend / UI foundation

- **Component library / design system:** none beyond Pico.css; shared Jinja2 macros in
  `osvitni/web/templates/_macros.html` (form field, region picker, stat tile, data table)
- **Design tokens:** Pico.css CSS variables, overridden in `osvitni/web/static/css/app.css`
  (`--pico-primary` etc.); light + dark from Pico's built-in themes
- **Styling approach:** classless/semantic Pico.css + one small `app.css`; no Tailwind, no CSS build
- **Shared primitives:** `base.html` layout (header, main container, footer with data-source
  attribution for the archive, MIT licence) + `_macros.html`
- **State / data-fetching:** server-rendered forms (POST → page); charts fetch JSON with plain
  `fetch()` in `osvitni/web/static/js/`; no SPA framework
- **Closest UI precedent:** the scaffold's `osvitni/web/templates/index.html` (home page extending
  `base.html`) — every new page extends `base.html` and reuses `_macros.html`

## Where things live / closest precedents

- A new analysis / calculation → pure function in `osvitni/losses/overlap.py` (or a new pure module)
  + unit tests in `tests/unit/`, modelled on the overlap function the first feature adds.
- A new data source / import → `osvitni/alerts/sources/<name>.py` + a command in
  `osvitni/alerts/cli.py`, modelled on the archive importer.
- A new page → route in `osvitni/web/routes.py` + template extending `base.html`, modelled on
  `index.html`.
- A new table → a migration pair staged by `/sdd:data-model`, SQL access in that module's `repo.py`.

## Constraints & known tech-debt

- **Deadline:** local test version by 2026-12-11; public site before 2027-01 (idea-brief §4) —
  prefer the simplest thing that works; no extra infrastructure.
- **Token secrecy:** alerts.in.ua token server-side only (idea-brief §5, ADR-0001).
- **Rate limits:** alerts.in.ua history endpoint 2 req/min, general 8–12 req/min per IP — the
  collector must throttle and be resumable (idea-brief §6 table).
- **Two data sources** (archive vs. alerts.in.ua) — every stored alert keeps its `source`; the switch
  date must be reportable for the МАН paper (idea-brief §6 risk 2).
- **Granularity:** schools located to raion level; hromada-only alerts are not attributed to a school
  (idea-brief §5).
- **SQLite single-writer:** fine for one daily collector; revisit only if concurrent writers appear
  (ADR-0002).
- **Attribution:** archive is MIT-licensed and requests an attribution link — shown in the footer.
- **Open (decide in `specify`):** timetable upload format; whether uploaded timetables are stored
  (default assumption: processed in memory, not persisted).

## Reconciliation with the authored architecture doc

No authored architecture doc; this map is the current reference. Product context lives in
`docs/idea-brief.md` and is consistent with this foundation (rented server instead of GitHub Pages,
token server-side, archive + alerts.in.ua sources, raion granularity).
