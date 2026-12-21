"""Alert sources we combine. Adding a source = a parser module + one entry here.

`granularity` is the finest area a source reports: 'raion' sources also have whole-oblast and
hromada rows; 'oblast' sources only say "the oblast is under alert". Sources are tried in
`priority` order (lower first) for each day; a day goes to the first source that covers it whole.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceInfo:
    name: str  # value of alerts.source
    label: str  # Ukrainian, for the UI
    granularity: str  # 'raion' | 'oblast'
    priority: int


SOURCES: dict[str, SourceInfo] = {
    s.name: s
    for s in (
        # The reference: complete for the days it covers, published daily (00:00 UTC).
        SourceInfo("archive_official", "Офіційні дані (ukrainealarm)", "raion", 10),
        # Collected every few hours; fills recent days before the archive publishes them and
        # any new archive gap. Only ~1 month of history, so it must be collected regularly.
        SourceInfo("alerts_in_ua", "alerts.in.ua", "raion", 15),
        # Oblast level only, but covers 1 Sep – 1 Nov 2026 where the official archive has a gap.
        SourceInfo("archive_volunteer", "Волонтерські дані (eTryvoga)", "oblast", 20),
    )
}


def by_priority() -> list[SourceInfo]:
    return sorted(SOURCES.values(), key=lambda s: s.priority)
