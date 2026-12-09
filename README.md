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
flask --app osvitni import-archive   # downloads ~30 MB, ~1 min
flask --app osvitni run --debug
```

**Linux / macOS**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env          # then edit .env
flask --app osvitni db upgrade
flask --app osvitni import-archive   # downloads ~30 MB, ~1 min
flask --app osvitni run --debug
```

Open http://127.0.0.1:5000/.

## Configuration (`.env`)

| Variable | Meaning | Default |
|---|---|---|
| `SECRET_KEY` | Flask secret key | `dev` |
| `DATABASE_PATH` | SQLite file | `instance/osvitni.sqlite3` |
| `ALERTS_IN_UA_TOKEN` | alerts.in.ua API token (server-side only) | empty |

## Development

```bash
pytest                                  # tests
ruff check . && ruff format --check .   # lint + format
flask --app osvitni db downgrade        # revert the latest migration
```

Architecture and conventions: `docs/architecture-map.md`, `CLAUDE.md`.
