# osvitni-vtraty — working notes for Claude

Web app that estimates how much lesson time a Ukrainian school loses to air-raid alerts (МАН
research project). Product intent: `docs/idea-brief.md`. Architecture + conventions (source of
truth): `docs/architecture-map.md`, ADRs in `docs/adr/`. Feature work follows the SDD pipeline
(`docs/features/<slug>/`).

## Commands

```bash
python -m venv .venv            # Windows: .venv\Scripts\activate · Linux: source .venv/bin/activate
pip install -e ".[dev]"         # build / install
flask --app osvitni db upgrade  # apply migrations (db downgrade reverts the latest)
flask --app osvitni import-archive  # load the public alerts archive (--file local.csv, --since)
flask --app osvitni run --debug # run locally
pytest                          # tests
ruff check . && ruff format --check .   # lint + format check
```

## Conventions

- **Modules:** one sub-package per domain module under `osvitni/` (`regions`, `alerts`,
  `timetable`, `losses`, `web`). Layer files: `model.py` (dataclasses, no I/O) · `repo.py` (SQL
  only) · `service.py` (orchestration) · `cli.py` / `routes.py` (entry points). Entry points are a
  blueprint or a CLI group registered in `create_app()` (`osvitni/__init__.py`). No module-level
  app or DB globals.
- **Dependency direction:** `web` / `cli` → `service` → `repo` + pure functions. The loss core
  (`losses/overlap.py`) and `timetable/parse.py` are **pure**: no Flask, no DB, no clock.
- **Time:** store timestamps as UTC ISO-8601 `TEXT` (`2026-09-01T06:30:00Z`). Lesson times are
  `Europe/Kyiv` wall-clock; convert with `zoneinfo` before overlap math. Overlap math works in UTC
  `datetime`s only.
- **Persistence:** SQL only in `repo.py`, parameterized (`?`) queries, rows returned as dataclasses.
  Connection via `osvitni.db.get_db()`. IDs are `INTEGER PRIMARY KEY`; external records dedup on
  `UNIQUE(source, source_id)`.
- **Migrations:** `migrations/NNNN_snake_name.up.sql` + matching `.down.sql`, applied by
  `flask db upgrade`, reverted by `flask db downgrade`, tracked in `schema_migrations`
  (`osvitni/migrate.py`). New ones are staged by `/sdd:data-model` and promoted by `implement`.
- **Errors:** raise `ValidationError` (400) / `NotFound` (404) / `UpstreamError` (502) from
  `osvitni/errors.py`. HTML pages get a Ukrainian message; `/api/*` gets
  `{"error": {"code": "...", "message": "..."}}`. Never leak tracebacks or tokens.
- **Secrets:** `ALERTS_IN_UA_TOKEN` is read only by `osvitni/alerts/sources/alerts_in_ua.py`; it
  never reaches templates, JS or JSON. Config comes from env / git-ignored `.env`.
- **Language:** code, identifiers, commits in English; all user-facing UI text in Ukrainian.
- **UI:** pages extend `web/templates/base.html` and reuse `_macros.html`; Pico.css classless +
  `static/css/app.css`; charts via vendored Chart.js fed by `/api/*` JSON. No npm, no CDN.
- **Tests:** `tests/unit/` for pure functions (table-driven), `tests/integration/` with the `app` /
  `client` fixtures from `tests/conftest.py` (temporary migrated SQLite). Smoke test:
  `tests/integration/test_smoke.py`.
- **Lint / format:** ruff, line length 100 (config in `pyproject.toml`).
