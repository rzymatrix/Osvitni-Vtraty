"""Environment-driven settings (loaded from a git-ignored .env via python-dotenv)."""

import os
from datetime import date
from pathlib import Path

# Current school year: alert history before this date is neither imported nor analysed.
SCHOOL_YEAR_START = date(2026, 9, 1)


def load_config(instance_path: str) -> dict:
    """Return the app config from environment variables, with local-dev defaults.

    An empty value (e.g. `DATABASE_PATH=` copied from .env.example) means "use the default".
    """
    return {
        "SECRET_KEY": os.environ.get("SECRET_KEY") or "dev",
        "DATABASE_PATH": os.environ.get("DATABASE_PATH")
        or str(Path(instance_path) / "osvitni.sqlite3"),
        # Read only by osvitni/alerts/sources/alerts_in_ua.py; never exposed to templates/JSON.
        "ALERTS_IN_UA_TOKEN": (os.environ.get("ALERTS_IN_UA_TOKEN") or "").strip(),
        # Which oblasts `flask collect-alerts` downloads: "all" or "Харківська область, м. Київ".
        # Schools' oblasts are always included.
        "ALERTS_IN_UA_OBLASTS": os.environ.get("ALERTS_IN_UA_OBLASTS") or "all",
    }
