"""The rules of «Методика розрахунку», with its own §9 example as the first test."""

from datetime import UTC, date, datetime, time, timedelta

import pytest

from osvitni.losses.overlap import KYIV
from osvitni.losses.school import (
    Query,
    Slot,
    day_segments,
    is_remote,
    school_report,
    slot_loss,
)
from osvitni.settings.model import Holiday, RemoteModel, Settings
from osvitni.timetable.school import ClassLesson, SchoolClass

BELLS = [("08:30", "09:15"), ("09:25", "10:10"), ("10:30", "11:15"), ("11:35", "12:20")]
TUE = date(2026, 9, 1)


def lesson(weekday, no, subject="Математика", parity=None):
    start, end = BELLS[no - 1]
    return ClassLesson(
        weekday, no, time.fromisoformat(start), time.fromisoformat(end), subject, parity
    )


def school_class(name="1-А", lessons=None, grade=1):
    return SchoolClass(name, grade, tuple(lessons or [lesson(1, n) for n in (1, 2, 3, 4)]))


def alert(day, start, end):
    def at(text):
        return datetime.combine(day, time.fromisoformat(text), tzinfo=KYIV).astimezone(UTC)

    return at(start), at(end)


def report(alerts, settings=None, classes=None, first=TUE, last=TUE, until=None, subjects=None):
    q = Query(first, last, until, tuple(classes or [school_class()]), subjects)
    return school_report(q, alerts, settings or Settings())


def losses(r, day=TUE):
    return [x.get("lost") for x in r["days"][day.isoformat()]["slots"]]


def test_the_worked_example_of_the_methodology():
    r = report([alert(TUE, "06:09", "09:24"), alert(TUE, "11:06", "12:08")])
    assert losses(r) == [45, 4, 9, 38]
    slots = r["days"]["2026-09-01"]["slots"]
    assert [x["status"] for x in slots] == ["full", "partial", "partial", "partial"]
    assert r["T"]["lost"] == 96 and r["T"]["scheduled"] == 180
    parts = ("classroom", "online", "shelter", "trans")
    assert sum(r["T"][k] for k in parts) == 180  # §7.2: the parts add up to all lesson time


def test_an_alert_over_before_lessons_changes_nothing():
    r = report([alert(TUE, "06:00", "08:29")])
    assert r["T"]["lost"] == 0 and r["alerts"] == {"total": 1, "learn": 0, "out": 1}


@pytest.mark.parametrize("start", ["07:00", "08:29"])
def test_lessons_that_begin_in_the_shelter_have_no_way_there(start):
    # The alert started before 08:30. The time in the shelter follows the setting.
    for shelter_learning, lost in ((False, 35), (True, 5)):
        r = report([alert(TUE, start, "09:00")], Settings(shelter_learning=shelter_learning))
        assert losses(r) == [lost, 0, 0, 0]
        assert r["T"]["trans"] == 5 and r["T"]["shelter"] == 30


def test_an_alert_that_starts_with_the_first_bell_has_the_way_there():
    r = report([alert(TUE, "08:30", "09:00")], Settings(shelter_learning=True))
    assert losses(r) == [10, 0, 0, 0]


def test_second_alert_right_after_a_morning_one_follows_the_general_rule():
    # 07:00-09:00, then 09:05: no time to go back and return, so the class stays in the shelter.
    alerts = [alert(TUE, "07:00", "09:00"), alert(TUE, "09:05", "10:00")]
    assert losses(report(alerts)) == [45, 40, 0, 0]
    assert losses(report(alerts, Settings(shelter_learning=True))) == [0, 5, 0, 0]


def test_close_alerts_are_one_event_and_distant_ones_are_two():
    s = Settings()
    near = day_segments([(600, 610), (619, 640)], 510, 740, False, s)
    assert near == [("trans", 600, 605), ("shelter", 605, 640), ("trans", 640, 645)]
    far = day_segments([(600, 610), (625, 640)], 510, 740, False, s)
    assert [k for k, *_ in far] == ["trans", "shelter", "trans"] * 2


def test_shelter_lessons_lose_only_the_way():
    r = report([alert(TUE, "10:30", "11:15")], Settings(shelter_learning=True))
    assert losses(r) == [0, 0, 5, 0] and r["T"]["shelter"] == 40


@pytest.mark.parametrize(
    ("minutes", "status"), [(0.5, "ok"), (1, "partial"), (40, "partial"), (40.5, "full")]
)
def test_status_limits(minutes, status):
    slot = Slot(1, 510, 555, ("Математика",))
    r = slot_loss(slot, [("shelter", 510, 510 + minutes)], False, Settings())
    assert r["status"] == status


def test_remote_days_have_no_way_to_the_shelter():
    model = RemoteModel(1, 1, date(2026, 8, 31), date(2026, 9, 30), frozenset({"1-А"}))
    r = report([alert(TUE, "10:40", "10:50")], Settings(remote=(model,)))  # Tuesday: remote
    assert losses(r) == [0, 0, 10, 0]
    assert r["T"]["trans"] == 0 and r["T"]["online"] == 170
    # §7.2: the pupils are at home, so an alert is not time in the school shelter
    assert r["T"]["shelter"] == 0 and r["T"]["onlineAlert"] == 10
    r = report(
        [alert(TUE, "10:40", "10:50")], Settings(remote=(model,), remote_alert_learning=True)
    )
    assert r["T"]["lost"] == 0 and r["T"]["shelter"] == 0 and r["T"]["onlineAlert"] == 10


def test_time_parts_of_remote_and_in_person_classes_add_up():
    model = RemoteModel(1, 1, date(2026, 8, 31), date(2026, 9, 30), frozenset({"1-А"}))
    classes = [school_class("1-А"), school_class("1-Б")]  # on Tuesday 1-А is remote, 1-Б is not
    r = report([alert(TUE, "10:35", "10:50")], Settings(remote=(model,)), classes=classes)
    assert r["T"]["onlineAlert"] == 15 and r["T"]["shelter"] == 10 and r["T"]["trans"] == 10
    parts = ("classroom", "online", "onlineAlert", "shelter", "trans")
    assert sum(r["T"][k] for k in parts) == r["T"]["scheduled"] == 360


def test_remote_cycle_starts_on_monday_and_pauses_over_holidays():
    s = Settings(
        holidays=(Holiday("", date(2026, 9, 14), date(2026, 9, 18)),),
        remote=(RemoteModel(5, 5, date(2026, 9, 1), date(2026, 10, 30), frozenset({"9А"})),),
    )
    remote = [
        d for d in (date(2026, 9, 1) + timedelta(days=i) for i in range(35))
        if d.weekday() < 5 and is_remote(d, "9А", s)
    ]  # fmt: skip
    # Week of 31 Aug in class, 7-11 Sep remote, holidays, 21-25 Sep in class, 28 Sep - 2 Oct remote
    assert remote[0] == date(2026, 9, 7) and remote[4] == date(2026, 9, 11)
    assert remote[-5:] == [date(2026, 9, 28) + timedelta(days=i) for i in range(5)]
    assert not is_remote(date(2026, 9, 8), "9Б", s)


def test_parallel_groups_count_once_in_totals_and_for_each_subject():
    c = school_class(lessons=[lesson(1, 1, "Англійська мова"), lesson(1, 1, "Українська мова")])
    r = report([alert(TUE, "08:40", "08:50")], classes=[c])
    assert r["T"]["scheduled"] == 45 and r["L"]["total"] == 1
    assert {x["name"]: x["lost"] for x in r["bySubj"]} == {
        "Англійська мова": 15, "Українська мова": 15
    }  # fmt: skip
    one = report([], classes=[c], subjects=frozenset({"Англійська мова"}))
    assert [x["name"] for x in one["bySubj"]] == ["Англійська мова"]
    both = report([], classes=[c], subjects=frozenset({"Англійська мова", "Українська мова"}))
    assert both["T"]["scheduled"] == 45


@pytest.mark.parametrize(("weeks", "expected"), [(0, "Хімія"), (1, "Географія"), (2, "Хімія")])
def test_the_week_of_1_september_is_odd(weeks, expected):
    c = school_class(lessons=[lesson(1, 1, "Хімія", "odd"), lesson(1, 1, "Географія", "even")])
    day = TUE + timedelta(weeks=weeks)
    r = report([], classes=[c], first=day, last=day)
    assert [x["name"] for x in r["bySubj"]] == [expected]


def test_lessons_after_the_last_known_moment_are_not_counted():
    until = alert(TUE, "10:20", "10:20")[0]
    r = report([], until=until)
    assert r["L"]["total"] == 2 and r["learningDays"] == 1
    assert [x["status"] for x in r["days"]["2026-09-01"]["slots"]][2:] == ["pending", "pending"]


def test_weekends_holidays_and_days_without_data_are_skipped():
    c = school_class(lessons=[lesson(d, 1) for d in range(5)])
    s = Settings(holidays=(Holiday("", date(2026, 9, 9), date(2026, 9, 9)),))
    q = Query(
        date(2026, 9, 7), date(2026, 9, 13), None, (c,),
        no_data_days=frozenset({date(2026, 9, 10)}),
    )  # fmt: skip
    assert school_report(q, [], s)["learningDays"] == 3


def test_alerts_during_a_subjects_lessons():
    c = school_class(lessons=[lesson(1, 1, "Хімія"), lesson(1, 3, "Фізика")])
    alerts = [
        alert(TUE, "09:30", "09:40"),
        alert(TUE, "10:40", "10:50"),
        alert(TUE, "20:00", "21:00"),
    ]
    assert report(alerts, classes=[c])["alerts"] == {"total": 3, "learn": 2, "out": 1}
    physics = report(alerts, classes=[c], subjects=frozenset({"Фізика"}))
    assert physics["alerts"] == {"total": 3, "learn": 1, "out": 2}


def test_breakdowns():
    c = school_class(lessons=[lesson(1, 1), lesson(2, 1)])
    r = report([alert(TUE, "08:31", "09:15")], classes=[c], last=TUE + timedelta(days=1))
    assert [(x["k"], x["lost"]) for x in r["when"]["dw"]] == [(2, 44), (3, 0)]
    assert [(x["k"], x["n"], x["hit"]) for x in r["when"]["mon"]] == [("2026-09", 2, 1)]
    assert r["when"]["idx"][0]["p"] == pytest.approx(44 / 90 * 100, abs=0.1)
