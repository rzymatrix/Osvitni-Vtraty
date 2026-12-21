"""Parser for the Vadimkin/ukrainian-air-raid-sirens-dataset official CSV (MIT licence)."""

import csv
import hashlib
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime

from ...regions.names import canonical_oblast
from ..model import Alert

ARCHIVE_URL = (
    "https://raw.githubusercontent.com/Vadimkin/ukrainian-air-raid-sirens-dataset/"
    "main/datasets/official_data_uk.csv"
)
SOURCE = "archive_official"


def _to_utc_text(value: str) -> str | None:
    value = value.strip()
    if not value:
        return None
    dt = datetime.fromisoformat(value).astimezone(UTC)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_rows(lines: Iterable[str]) -> Iterator[Alert]:
    for row in csv.DictReader(lines):
        started = _to_utc_text(row["started_at"])
        if started is None or row["level"] not in ("oblast", "raion", "hromada"):
            continue
        key = "|".join((row["oblast"], row["raion"], row["hromada"], row["level"], started))
        yield Alert(
            source=SOURCE,
            source_id=hashlib.sha1(key.encode("utf-8")).hexdigest(),
            oblast=canonical_oblast(row["oblast"]),
            raion=row["raion"].strip(),
            hromada=row["hromada"].strip(),
            level=row["level"],
            started_at=started,
            finished_at=_to_utc_text(row["finished_at"]),
            alert_level=(row.get("alert_level") or "").strip(),
        )
