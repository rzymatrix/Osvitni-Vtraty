"""Parser for the Vadimkin/ukrainian-air-raid-sirens-dataset volunteer CSV (eTryvoga, MIT).

Columns: region, started_at, finished_at, naive, alert_level. Oblast granularity only: since
5 Sep 2026 an oblast counts as under alert while any of its districts is. `naive` = True means no
end was announced and the archive set finished_at = start + 30 min.
"""

import csv
import hashlib
from collections.abc import Iterable, Iterator

from ...regions.names import canonical_oblast
from ..model import Alert
from .archive import _to_utc_text

VOLUNTEER_URL = (
    "https://raw.githubusercontent.com/Vadimkin/ukrainian-air-raid-sirens-dataset/"
    "main/datasets/volunteer_data_uk.csv"
)
SOURCE = "archive_volunteer"


def parse_rows(lines: Iterable[str]) -> Iterator[Alert]:
    for row in csv.DictReader(lines):
        started = _to_utc_text(row["started_at"])
        region = row["region"].strip()
        if started is None or not region:
            continue
        oblast = canonical_oblast(region)  # "Київ" -> "м. Київ"
        yield Alert(
            source=SOURCE,
            source_id=hashlib.sha1(f"{oblast}|{started}".encode()).hexdigest(),
            oblast=oblast,
            raion="",
            hromada="",
            level="oblast",
            started_at=started,
            finished_at=_to_utc_text(row["finished_at"]),
            alert_level=(row.get("alert_level") or "").strip(),
            end_estimated=row.get("naive", "").strip().lower() == "true",
        )
