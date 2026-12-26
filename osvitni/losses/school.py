"""Lost lesson time of a whole school, by the rules of «Методика розрахунку». Pure.

No Flask, no DB, no clock. Section numbers (§) refer to that document. Alerts come in as UTC
intervals; inside one school day everything is minutes from Kyiv midnight. Clock changes happen on
Sundays at night, so on school days these minutes equal the wall clock.

A lesson is one time slot of one class. Parallel groups share a slot: the slot's time counts once in
all totals, while each of its subjects gets the lesson in the subject figures.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta

from ..settings.model import Settings
from ..timetable.model import EVEN, ODD
from ..timetable.school import SchoolClass
from .overlap import KYIV, Interval, week_parity

FULL_SHARE = 0.9  # §6: from 90 % of the lesson it is fully lost
MIN_LOST = 1  # §6: under a minute is "not lost"

Minutes = tuple[float, float]
Segment = tuple[str, float, float]  # 'trans' | 'shelter' | 'learn', from, to


@dataclass(frozen=True)
class Slot:
    no: int
    start: int
    end: int
    subjects: tuple[str, ...]


@dataclass
class Tally:
    """Lost and scheduled minutes, lessons and lessons with a loss."""

    lost: float = 0.0
    scheduled: int = 0
    n: int = 0
    hit: int = 0

    def add(self, lost: float, length: int) -> None:
        self.lost += lost
        self.scheduled += length
        self.n += 1
        self.hit += lost >= MIN_LOST

    def as_json(self) -> dict:
        percent = 100 * self.lost / self.scheduled if self.scheduled else 0.0
        return {
            "lost": round(self.lost, 2), "scheduled": self.scheduled,
            "n": self.n, "hit": self.hit, "p": round(percent, 3),
        }  # fmt: skip


@dataclass(frozen=True)
class Query:
    first: date
    last: date
    until: datetime | None  # alert data is complete up to here; later lessons are not counted
    classes: tuple[SchoolClass, ...]
    subjects: frozenset[str] | None = None  # None = every subject
    no_data_days: frozenset[date] = field(default=frozenset())  # days no alert source covers


def day_slots(c: SchoolClass, weekday: int, parity: str) -> tuple[Slot, ...]:
    """The class's lessons on a weekday of an odd / even week."""
    found: dict[int, Slot] = {}
    for x in c.lessons:
        if x.weekday != weekday or x.parity not in (None, parity):
            continue
        old = found.get(x.no)
        subjects = (*old.subjects, x.subject) if old else (x.subject,)
        found[x.no] = Slot(
            x.no, x.start.hour * 60 + x.start.minute, x.end.hour * 60 + x.end.minute, subjects
        )
    return tuple(found[no] for no in sorted(found))


def is_holiday(day: date, s: Settings) -> bool:
    return any(h.first <= day <= h.last for h in s.holidays)


def is_learning_day(day: date, s: Settings) -> bool:
    """§2: Monday to Friday, not a holiday."""
    return day.weekday() < 5 and not is_holiday(day, s)


def is_remote(day: date, class_name: str, s: Settings) -> bool:
    """§3: the first model with this class decides; the cycle counts school days from the Monday
    of the model's first week and pauses over the holidays."""
    model = next((m for m in s.remote if class_name in m.classes), None)
    if model is None or not model.first <= day <= model.last:
        return False
    monday = model.first - timedelta(days=model.first.weekday())
    k = sum(is_learning_day(monday + timedelta(days=i), s) for i in range((day - monday).days))
    return k % (model.in_person + model.remote) >= model.in_person


def day_segments(
    alerts: list[Minutes], first: float, last: float, remote: bool, s: Settings
) -> list[Segment]:
    """§4: what the class does during the alerts of a day whose lessons run `first`..`last`."""
    hits = [(a, b) for a, b in alerts if a < last and b > first]
    if remote:
        return [("shelter", max(a, first), b) for a, b in hits]
    # One event = an alert, or several with no time between them to go back and return.
    events: list[dict] = []
    for a, b in hits:
        start = max(a, first)
        if events and start <= events[-1]["end"] + s.to_shelter + s.from_shelter:
            events[-1]["end"] = max(events[-1]["end"], b)
        else:
            events.append({"start": start, "end": b, "early": a < first, "first_end": b})
    segments: list[Segment] = []
    for e in events:
        if e["early"]:  # lessons begin in the shelter: no way there, no loss
            learn_end = e["end"] if s.morning_learning_continues else e["first_end"]
            end = e["end"]
            segments += [("learn", first, learn_end), ("shelter", learn_end, end)]
        else:
            inside = e["start"] + s.to_shelter
            end = max(inside, e["end"])
            segments += [("trans", e["start"], inside), ("shelter", inside, end)]
        segments.append(("trans", end, end + s.from_shelter))
    return [x for x in segments if x[2] > x[1]]


def _overlap(a: float, b: float, x: float, y: float) -> float:
    return max(0.0, min(b, y) - max(a, x))


def slot_loss(slot: Slot, segments: list[Segment], remote: bool, s: Settings) -> dict:
    """§5–6: lost minutes and status of one lesson."""
    length = slot.end - slot.start
    parts = {"trans": 0.0, "shelter": 0.0, "learn": 0.0}
    for kind, a, b in segments:
        parts[kind] += _overlap(slot.start, slot.end, a, b)
    trans = min(parts["trans"], length)
    shelter = min(parts["shelter"], length - trans)
    learn = min(parts["learn"], length - trans - shelter)
    if remote:
        lost = 0.0 if s.remote_alert_learning else shelter
    else:
        lost = trans + (0.0 if s.shelter_learning else shelter)
    status = "full" if lost >= FULL_SHARE * length else "partial" if lost >= MIN_LOST else "ok"
    return {"lost": lost, "tr": trans, "sh": shelter, "shL": learn, "len": length, "status": status}


def school_report(q: Query, alerts: Iterable[Interval], s: Settings) -> dict:
    """Everything one view of the dashboard shows (§7), as plain JSON-able data."""
    alerts = sorted(alerts)
    year_start = date(q.first.year if q.first.month >= 8 else q.first.year - 1, 9, 1)
    slots = {
        (c.name, weekday, parity): day_slots(c, weekday, parity)
        for c in q.classes for weekday in range(5) for parity in (ODD, EVEN)
    }  # fmt: skip

    # §7.2; onlineAlert = alert time during remote lessons: at home, not in the school shelter
    time_spent = dict.fromkeys(
        ("classroom", "online", "onlineAlert", "shelter", "trans", "lost"), 0.0
    )
    scheduled = 0
    statuses = {"ok": 0, "partial": 0, "full": 0}
    by_subject: dict[str, Tally] = {}
    by_class: dict[str, dict] = {}
    by_no: dict[int, Tally] = {}
    by_weekday: dict[int, Tally] = {}
    by_month: dict[str, Tally] = {}
    learning_days = 0
    detail: dict[str, dict] = {}
    # The time an alert must touch to count as "during lessons" (§7.4), per day.
    windows: dict[date, list[Minutes]] = {}

    for i in range((q.last - q.first).days + 1):
        day = q.first + timedelta(days=i)
        if not is_learning_day(day, s) or day in q.no_data_days:
            continue
        midnight = _midnight(day)
        today = [
            ((a - midnight).total_seconds() / 60, (b - midnight).total_seconds() / 60)
            for a, b in alerts
            if a < midnight + timedelta(days=1) and b > midnight
        ]
        until = (q.until - midnight).total_seconds() / 60 if q.until else 1e9
        parity = week_parity(day, year_start)
        if not s.first_week_odd:
            parity = EVEN if parity == ODD else ODD
        month = day.isoformat()[:7]
        counted = False
        segments_of: dict[tuple, list[Segment]] = {}  # same for classes with the same hours
        for c in q.classes:
            lessons = slots[c.name, day.weekday(), parity]
            if not lessons:
                continue
            remote = is_remote(day, c.name, s)
            key = (lessons[0].start, lessons[-1].end, remote)
            if key not in segments_of:
                segments_of[key] = day_segments(today, *key, s)
            segments = segments_of[key]
            wanted = [x for x in lessons if q.subjects is None or q.subjects & set(x.subjects)]
            if q.subjects is None:
                windows.setdefault(day, []).append((lessons[0].start, lessons[-1].end))
            else:
                windows.setdefault(day, []).extend((x.start, x.end) for x in wanted)
            records = []
            for x in wanted:
                if x.end > until:  # the lesson is not over yet, or its alerts are not known yet
                    records.append({**_slot_json(x), "status": "pending"})
                    continue
                r = slot_loss(x, segments, remote, s)
                length, lost = r["len"], r["lost"]
                counted = True
                scheduled += length
                time_spent["lost"] += lost
                time_spent["trans"] += r["tr"]
                time_spent["onlineAlert" if remote else "shelter"] += r["sh"] + r["shL"]
                time_spent["online" if remote else "classroom"] += (
                    length - r["tr"] - r["sh"] - r["shL"]
                )
                statuses[r["status"]] += 1
                for subject in x.subjects:
                    if q.subjects is None or subject in q.subjects:
                        by_subject.setdefault(subject, Tally()).add(lost, length)
                cls = by_class.setdefault(c.name, {"tally": Tally(), "partial": 0, "full": 0})
                cls["tally"].add(lost, length)
                if r["status"] != "ok":
                    cls[r["status"]] += 1
                by_no.setdefault(x.no, Tally()).add(lost, length)
                by_weekday.setdefault(day.isoweekday(), Tally()).add(lost, length)
                by_month.setdefault(month, Tally()).add(lost, length)
                records.append({**_slot_json(x), **{k: _r(v) for k, v in r.items()}})
            if len(q.classes) == 1 and q.subjects is None:
                detail[day.isoformat()] = {
                    "online": remote,
                    "slots": records,
                    "segs": [[kind, _r(a), _r(b)] for kind, a, b in segments],
                    "alerts": [[_r(a), _r(b)] for a, b in today],
                }
        learning_days += counted

    return {
        "from": q.first.isoformat(),
        "to": q.last.isoformat(),
        "learningDays": learning_days,
        "classes": len(q.classes),
        "alerts": _alert_counts(alerts, q, windows),
        "T": {**{k: _r(v) for k, v in time_spent.items()}, "scheduled": scheduled},
        "L": {**statuses, "total": sum(statuses.values())},
        "bySubj": _ranking({"name": k, **t.as_json()} for k, t in by_subject.items()),
        "byCls": _ranking(
            {"id": k, "partial": v["partial"], "full": v["full"], **v["tally"].as_json()}
            for k, v in by_class.items()
        ),
        "when": {
            name: [{"k": k, **t.as_json()} for k, t in sorted(group.items())]
            for name, group in (("idx", by_no), ("dw", by_weekday), ("mon", by_month))
        },
        "days": detail,
    }


def _r(value):
    return round(value, 2) if isinstance(value, float) else value


def _slot_json(x: Slot) -> dict:
    return {"no": x.no, "start": x.start, "end": x.end, "subjects": list(x.subjects)}


def _ranking(items: Iterable[dict]) -> list[dict]:
    return sorted(items, key=lambda x: -x["p"])


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time(0), tzinfo=KYIV).astimezone(UTC)


def _alert_counts(alerts: list[Interval], q: Query, windows: dict[date, list[Minutes]]) -> dict:
    """§7.4: alerts that began within the period; how many of them touched lesson time."""
    total = learn = 0
    for a, b in alerts:
        first, last = a.astimezone(KYIV).date(), b.astimezone(KYIV).date()
        if not q.first <= first <= q.last:
            continue
        total += 1
        for i in range((last - first).days + 1):
            day = first + timedelta(days=i)
            spans = windows.get(day)
            if not spans:
                continue
            midnight = _midnight(day)
            x = (a - midnight).total_seconds() / 60
            y = (b - midnight).total_seconds() / 60
            if q.subjects is None:  # from the earliest to the latest lesson of the classes
                spans = [(min(p for p, _ in spans), max(r for _, r in spans))]
            if any(x < end and y > start for start, end in spans):
                learn += 1
                break
    return {"total": total, "learn": learn, "out": total - learn}
