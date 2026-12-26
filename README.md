# Освітні втрати (osvitni-vtraty)

Веб-застосунок, що оцінює, скільки навчального часу школа втрачає через повітряні тривоги:
обираєте область і район, завантажуєте розклад уроків — і бачите втрати за уроками та предметами.
Дослідницький проєкт МАН.

Дані про тривоги: архів
[ukrainian-air-raid-sirens-dataset](https://github.com/Vadimkin/ukrainian-air-raid-sirens-dataset)
(MIT) та API alerts.in.ua.

## Setup

Requires Python 3.12+.

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy .env.example .env        # then edit .env
flask --app osvitni db upgrade
flask --app osvitni import-archive   # downloads ~45 MB (official + volunteer), ~1 min
flask --app osvitni run --debug
```

**Linux / macOS**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env          # then edit .env
flask --app osvitni db upgrade
flask --app osvitni import-archive   # downloads ~45 MB (official + volunteer), ~1 min
flask --app osvitni run --debug
```

Open http://127.0.0.1:5000/.

## Configuration (`.env`)

| Variable | Meaning | Default |
|---|---|---|
| `SECRET_KEY` | Flask secret key | `dev` |
| `DATABASE_PATH` | SQLite file | `instance/osvitni.sqlite3` |
| `ALERTS_IN_UA_TOKEN` | alerts.in.ua API token (server-side only) | empty |

## Dashboard

```powershell
.\.venv\Scripts\flask.exe --app osvitni run     # then open http://127.0.0.1:5000/
```

- `/`: the start screen. A visitor uploads the timetable of one class or a whole school, picks the
  oblast and raion, and goes to the dashboard with their own report open.
- `/dashboard`: opens only from that form (a plain GET goes back to `/`) and shows only the
  uploaded file. A whole school has the tabs "Уся школа", "Класи", "Предмети"; one class has its
  groups and boys / girls. The kind of file is detected. The page only draws; the server calculates
  (`/api/my-report`) by the rules of «Методика розрахунку».
- The timetable and the settings live only in the open page: neither the server nor the browser
  stores them. By default there is no remote learning; each visitor adds their own.
- `/upload` (not linked any more): the older report for one class in any raion. A whole-school file uploaded here opens on
  the dashboard with that raion's alerts.

The timetable of all classes comes from the school program's Excel export (one sheet, "Клас - 5А"
blocks). Importing a new file replaces the old timetable; teachers and rooms are not stored:

```powershell
.\.venv\Scripts\flask.exe --app osvitni import-timetable "..\2026.11.02 учням (2).xlsx"
```

How it is counted: one timetable is applied to the whole period; a lesson of a class split into groups
counts once in the totals and once for each of its subjects; odd / even weeks start from the week of
1 September (a setting); today's lessons count once they are over and their alerts are downloaded.

## Alert data

Three sources are combined into one alert list per school (table `school_alerts`):

| Source | Detail | Why |
|---|---|---|
| Official archive (ukrainealarm) | raion | The reference. Has no data for 1 Sep and 7 Sep – 1 Nov 2026 |
| alerts.in.ua API | raion | Recent days before the archive publishes them; keeps only ~1 month, so it is collected on a schedule |
| Volunteer archive (eTryvoga) | oblast | Covers the official archive's gap |

Each Kyiv-time day takes the first source (in that order) that has data for the whole day. Today
counts up to the latest download, so the freshest source (usually alerts.in.ua) wins. Which
time a source covers is worked out from the data itself (`osvitni/alerts/coverage.py`), so a later
upstream backfill is picked up by the next import. The school is in Kyiv city for now (table
`schools`; see "Another region" below). Its area counts as under alert while any part of the oblast is (`alert_scope =
'oblast'`), which means the same thing in every source, so all days are comparable.

```bash
flask --app osvitni import-archive        # both archive files, then rebuilds the school list
flask --app osvitni collect-alerts        # last month from alerts.in.ua (needs ALERTS_IN_UA_TOKEN)
flask --app osvitni build-school-alerts   # rebuild only; prints which source each day uses
```

### Another region (any oblast, raion or city in Ukraine)

The archives always hold all of Ukraine, and `collect-alerts` downloads all 27 regions by default
(`ALERTS_IN_UA_OBLASTS=all`; the school's own region always comes first). Moving the school is one
command, which also rebuilds its alert list:

```bash
flask --app osvitni school show                                   # where the school is now
flask --app osvitni school regions                                # all oblasts
flask --app osvitni school regions --oblast "Харківська область"  # its raions
flask --app osvitni school set --oblast "Харківська область" --raion "Харківський район" --scope raion
```

`--scope oblast` (default) counts the school as under alert while any part of the oblast is; it means
the same in every source, so all days compare. `--scope raion` uses only whole-oblast alerts and the
school's raion; days that only have oblast-level data (1 Sep – 1 Nov 2026) fall back and are marked
"(oblast)" in the summary. Region names are normalised (`osvitni/regions/names.py`), so "Київ" and
"м. Київ" are the same region.

A full run for all of Ukraine takes about 14 minutes (the API allows 2 history requests a minute).
If one region fails, the rest are still collected; after 3 failures in a row the run stops and the
next run retries.

### Збір тривог за розкладом

alerts.in.ua returns only the last month. A missed run loses nothing as long as the collector runs
at least every few weeks; running it every 3 hours keeps today's data fresh. The archive is
published once a day at 00:00 UTC, so import it once a day after that.

**Windows (Task Scheduler)**: run once in PowerShell, from the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_windows_tasks.ps1
```

It creates (or replaces) two tasks: "osvitni collect-alerts" every 3 hours and "osvitni
import-archive" daily at 15:30. They run without a window (`scripts/run_job.pyw`), write their output
to `instance/logs/`, and catch up after a missed start. They need you to be logged in. "Last Run
Result" in Task Scheduler should be `0x0`; if not, read the log.

**Linux server (cron)**: `crontab -e`:

```cron
0 */3 * * *  cd /srv/osvitni-vtraty && .venv/bin/flask --app osvitni collect-alerts >> collect.log 2>&1
30 2 * * *   cd /srv/osvitni-vtraty && .venv/bin/flask --app osvitni import-archive >> import.log 2>&1
```

**Or keep a terminal open**: `flask --app osvitni collect-alerts --every 180` collects every
3 hours until you stop it. If one run fails, the error is printed and the loop continues.

## Development

```bash
pytest                                  # tests
ruff check . && ruff format --check .   # lint + format
flask --app osvitni db downgrade        # revert the latest migration
```

Architecture and conventions: `docs/architecture-map.md`, `CLAUDE.md`.
