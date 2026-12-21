"""alerts.in.ua API: the last month of alerts for one region (https://devs.alerts.in.ua/).

The API keeps only about a month of history, so `flask collect-alerts` must run regularly (see
README, "Збір тривог за розкладом"). This is the only module that reads ALERTS_IN_UA_TOKEN; the
token never leaves the server.

`parse_alerts` is pure. `fetch_month_ago` does the HTTP call.
"""

import time
from collections.abc import Iterable, Iterator

import httpx
from flask import current_app

from ...errors import UpstreamError
from ...regions.names import OBLASTS, canonical_oblast
from ..model import Alert
from .archive import _to_utc_text

SOURCE = "alerts_in_ua"
API = "https://api.alerts.in.ua/v1"
# The history endpoint has its own limit: 2 requests per minute.
HISTORY_MIN_INTERVAL_S = 31
# "month_ago" reaches back about 30 days; count fewer as covered, to stay safe.
COVERED_DAYS = 28

# Region UIDs from the devs.alerts.in.ua "Location UID" table (all 27 rows), keyed by our canonical
# oblast names. Asking for an oblast returns the alerts of all its raions (checked 2026-12-20).
OBLAST_UIDS: dict[str, int] = {
    "Хмельницька область": 3,
    "Вінницька область": 4,
    "Рівненська область": 5,
    "Волинська область": 8,
    "Дніпропетровська область": 9,
    "Житомирська область": 10,
    "Закарпатська область": 11,
    "Запорізька область": 12,
    "Івано-Франківська область": 13,
    "Київська область": 14,
    "Кіровоградська область": 15,
    "Луганська область": 16,
    "Миколаївська область": 17,
    "Одеська область": 18,
    "Полтавська область": 19,
    "Сумська область": 20,
    "Тернопільська область": 21,
    "Харківська область": 22,
    "Херсонська область": 23,
    "Черкаська область": 24,
    "Чернігівська область": 25,
    "Чернівецька область": 26,
    "Львівська область": 27,
    "Донецька область": 28,
    "Автономна Республіка Крим": 29,
    "м. Севастополь": 30,
    "м. Київ": 31,
}


def collection_order(setting: str, school_oblasts: list[str]) -> list[str]:
    """Oblasts to download, schools' oblasts first (their data is the freshest then).

    `setting` is ALERTS_IN_UA_OBLASTS: "all" (default) or a comma-separated list of oblast names.
    Collecting all of Ukraine keeps a month of history for regions a school may choose later.
    """
    if setting.strip().lower() in ("", "all"):
        wanted = list(OBLASTS)
    else:
        wanted = [canonical_oblast(x) for x in setting.split(",") if x.strip()]
    first = [o for o in dict.fromkeys(school_oblasts) if o in OBLAST_UIDS]  # always collected
    return first + [o for o in wanted if o not in first]


# alerts.in.ua location_type -> our alerts.level. A city with special status is a whole region.
_LEVELS = {"oblast": "oblast", "city": "oblast", "raion": "raion", "hromada": "hromada"}


def parse_alerts(items: Iterable[dict]) -> Iterator[Alert]:
    """Air-raid alerts only (not artillery shelling, urban fights, ...), in our Alert shape."""
    for a in items:
        level = _LEVELS.get(a.get("location_type", ""))
        started = _to_utc_text(a.get("started_at") or "")
        if a.get("alert_type") != "air_raid" or level is None or started is None:
            continue
        title = (a.get("location_title") or "").strip()
        oblast = canonical_oblast(a.get("location_oblast") or title)
        yield Alert(
            source=SOURCE,
            source_id=str(a["id"]),
            oblast=oblast,
            raion=title if level == "raion" else (a.get("location_raion") or "").strip(),
            hromada=title if level == "hromada" else "",
            level=level,
            started_at=started,
            finished_at=_to_utc_text(a.get("finished_at") or ""),
            alert_level=(a.get("alert_level") or "").strip(),
        )


def require_token() -> None:
    """Fail fast, before any download, when the token is missing."""
    if not current_app.config.get("ALERTS_IN_UA_TOKEN", ""):
        raise UpstreamError("ALERTS_IN_UA_TOKEN не задано: додайте його у файл .env")


def fetch_month_ago(uid: int) -> list[dict]:
    """Raw alert objects of the last month for one region UID."""
    token = current_app.config.get("ALERTS_IN_UA_TOKEN", "")
    if not token:
        raise UpstreamError("ALERTS_IN_UA_TOKEN не задано: додайте його у файл .env")
    for attempt in range(2):
        try:
            resp = httpx.get(
                f"{API}/regions/{uid}/alerts/month_ago.json",
                headers={"Authorization": f"Bearer {token}"},
                timeout=60,
            )
        except httpx.HTTPError as exc:
            raise UpstreamError(f"alerts.in.ua недоступний: {type(exc).__name__}") from None
        if resp.status_code != 429 or attempt:
            break
        time.sleep(61)  # rate limit: wait a minute and try once more
    if resp.status_code != 200:
        # Never echo the token or the full request back.
        raise UpstreamError(f"alerts.in.ua відповів кодом {resp.status_code} для регіону {uid}")
    return resp.json().get("alerts", [])
