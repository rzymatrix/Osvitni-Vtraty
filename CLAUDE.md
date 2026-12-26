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
flask --app osvitni import-archive  # load both archive CSVs (--dataset official|volunteer, --file, --since)
flask --app osvitni collect-alerts  # last month from alerts.in.ua (--every MIN to loop); schedule it
flask --app osvitni build-school-alerts  # rebuild school_alerts from all sources
flask --app osvitni school set --oblast "..." [--raion "..." --scope raion]  # move the school
flask --app osvitni import-timetable FILE.xlsx  # whole-school timetable (replaces the old one)
flask --app osvitni run --debug # run locally
pytest                          # tests
ruff check . && ruff format --check .   # lint + format check
```

## Conventions

- **Modules:** one sub-package per domain module under `osvitni/` (`regions`, `alerts`,
  `timetable`, `settings`, `losses`, `web`). Layer files: `model.py` (dataclasses, no I/O) · `repo.py` (SQL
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
- **Alert sources:** registry in `osvitni/alerts/sources/__init__.py` (priority + granularity);
  coverage is derived from the data (`alerts/coverage.py`); `alerts/combine.py` picks one source per
  Kyiv day and builds `school_alerts`. Loss calculation should read `school_alerts`, not `alerts`.
  Oblast names always go through `regions/names.py:canonical_oblast` (one spelling per region).
- **Whole-school loss:** `losses/school.py` is the pure implementation of
  `../prototype-dashboard/Методика розрахунку.md` (section numbers in its docstrings; the §9 example
  is a test). `losses/school_service.py` feeds it, `web/api.py` serves it, and
  `templates/dashboard.html` + `static/js/dashboard.js` only draw. The dashboard has its own CSS
  (from the prototype), not Pico. `losses/overlap.py` and `/upload` are the older one-class report.
- **Visitors' timetables only:** the site shows no built-in school. The start screen `/` posts a
  file (one class or a whole school, detected by `timetable/upload.py`) and a region to
  `POST /dashboard`; `GET /dashboard` redirects to `/`. The timetable and the calculation settings
  live only in the open page and are sent with each `POST /api/my-report`. Never store them: not in
  the DB, not in `localStorage` or cookies. The tables `classes` / `lessons` / `school_settings` and
  `import-timetable` are left from the one-school version; the web app does not read them.
  `schools` row 1 only says for which place `school_alerts` is prepared.
- **Secrets:** `ALERTS_IN_UA_TOKEN` is read only by `osvitni/alerts/sources/alerts_in_ua.py`; it
  never reaches templates, JS or JSON. Config comes from env / git-ignored `.env`.
- **Language:** code, identifiers, commits in English; all user-facing UI text in Ukrainian.
- **UI:** pages extend `web/templates/base.html` and reuse `_macros.html`; Pico.css classless +
  `static/css/app.css`; charts via vendored Chart.js fed by `/api/*` JSON. No npm, no CDN.
- **Tests:** `tests/unit/` for pure functions (table-driven), `tests/integration/` with the `app` /
  `client` fixtures from `tests/conftest.py` (temporary migrated SQLite). Smoke test:
  `tests/integration/test_smoke.py`.
- **Lint / format:** ruff, line length 100 (config in `pyproject.toml`).
