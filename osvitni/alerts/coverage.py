"""When does a source have data? Pure: no Flask, no DB, no clock.

Across Ukraine a new alert starts every few hours at most: in 2026 the longest natural pause
between alert starts in either archive was about 4.5 h. A longer pause therefore means the source
had no data, not that the country had no alerts. In both archives the pauses longer than 8 h are
exactly the gaps their README lists (29 Aug – 2 Sep and 7 Sep – 1 Nov 2026 official,
3–4 Dec 2026 volunteer). Computing coverage from the data means an upstream backfill is picked up
by the next import with no code change.
"""

from collections.abc import Iterable
from datetime import datetime, timedelta

Span = tuple[datetime, datetime]

GAP = timedelta(hours=8)


def spans_from_starts(starts: Iterable[datetime], gap: timedelta = GAP) -> list[Span]:
    """Covered spans of a nationwide source, from its alert start times."""
    ordered = sorted(starts)
    if not ordered:
        return []
    spans: list[Span] = []
    first = prev = ordered[0]
    for t in ordered[1:]:
        if t - prev > gap:
            if prev > first:
                spans.append((first, prev))
            first = t
        prev = t
    if prev > first:
        spans.append((first, prev))
    return spans


def merge_spans(spans: Iterable[Span]) -> list[Span]:
    """Overlapping or touching spans become one."""
    out: list[Span] = []
    for a, b in sorted(spans):
        if b <= a:
            continue
        if out and a <= out[-1][1]:
            if b > out[-1][1]:
                out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def covers(spans: Iterable[Span], start: datetime, end: datetime) -> bool:
    """True if one span holds all of [start, end)."""
    return any(a <= start and end <= b for a, b in spans)
