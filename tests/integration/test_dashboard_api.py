"""The dashboard page and its API on a small school with known alerts."""

from datetime import UTC, date, datetime, time

import pytest

from osvitni import create_app
from osvitni.alerts import repo as alerts_repo
from osvitni.alerts.model import AlertDay, SchoolAlert
from osvitni.db import connect
from osvitni.migrate import DEFAULT_MIGRATIONS_DIR, upgrade
from osvitni.timetable import repo as timetable_repo
from osvitni.timetable.school import ClassLesson, SchoolClass, SchoolTimetable

PERIOD = {"from": "2026-09-01", "to": "2026-09-04"}


def lesson(weekday, no, subject):
    start, end = {1: (time(8, 30), time(9, 15)), 2: (time(9, 25), time(10, 10))}[no]
    return ClassLesson(weekday, no, start, end, subject)


@pytest.fixture
def conn(tmp_path):
    conn = connect(str(tmp_path / "dash.sqlite3"))
    upgrade(conn, DEFAULT_MIGRATIONS_DIR)
    yield conn
    conn.close()


@pytest.fixture
def client(conn, tmp_path):
    classes = (
        SchoolClass("5А", 5, (lesson(1, 1, "Математика"), lesson(1, 2, "Здоров'я, безпека"))),
        SchoolClass("9Б", 9, (lesson(1, 1, "Хімія"), lesson(2, 1, "Математика"))),
    )
    timetable_repo.replace_timetable(conn, 1, SchoolTimetable("Розклад", classes), "")
    # Tuesday 1 Sep, 08:30-09:15 Kyiv = the whole first lesson; Thursday has no source.
    alert = SchoolAlert(
        datetime(2026, 9, 1, 5, 30, tzinfo=UTC),
        datetime(2026, 9, 1, 6, 15, tzinfo=UTC),
        "red",
        ("x",),
    )
    days = [AlertDay(date(2026, 9, d), "x", "oblast") for d in (1, 2)]
    days.append(AlertDay(date(2026, 9, 3), None, None))
    alerts_repo.replace_school_alerts(conn, 1, [alert], days, datetime(2026, 9, 4, tzinfo=UTC))
    app = create_app({"TESTING": True, "DATABASE_PATH": str(tmp_path / "dash.sqlite3")})
    return app.test_client()


def test_home_page_is_the_dashboard_with_local_assets(client):
    html = client.get("/").get_data(as_text=True)
    for asset in ("/static/css/dashboard.css", "/static/js/dashboard.js"):
        assert asset in html and client.get(asset).status_code == 200
    assert "Прототип" not in html


def test_meta(client):
    m = client.get("/api/meta").get_json()
    assert [c["id"] for c in m["classes"]] == ["5А", "9Б"]
    assert {s["name"]: s["classes"] for s in m["subjects"]}["Математика"] == 2
    assert m["bells"]["1"] == [510, 555] and m["alertsUntil"] == "04.09.2026 03:00"


def test_school_report(client):
    r = client.get("/api/report", query_string={"mode": "school", **PERIOD}).get_json()
    # Both classes lose lesson 1 (45 min); 5А's second lesson only 09:25 on: back by 09:20.
    assert r["T"]["lost"] == 90 and r["T"]["scheduled"] == 180
    assert r["L"] == {"ok": 2, "partial": 0, "full": 2, "total": 4}
    assert r["alerts"] == {"total": 1, "learn": 1, "out": 0} and r["days"] == {}


def test_one_class_has_its_days(client):
    q = {"mode": "class", "class": "5А", **PERIOD}
    r = client.get("/api/report", query_string=q).get_json()
    slots = r["days"]["2026-09-01"]["slots"]
    assert [(x["no"], x["status"], x["lost"]) for x in slots] == [(1, "full", 45), (2, "ok", 0)]
    assert r["days"]["2026-09-01"]["alerts"] == [[510, 555]]


def test_subject_names_may_contain_commas(client):
    q = {"mode": "subjects", "class": ["5А", "9Б"], "subject": ["Здоров'я, безпека"], **PERIOD}
    r = client.get("/api/report", query_string=q).get_json()
    assert [x["name"] for x in r["bySubj"]] == ["Здоров'я, безпека"] and r["alerts"]["learn"] == 0


@pytest.mark.parametrize(
    "query",
    [
        {"mode": "class", **PERIOD},
        {"mode": "class", "class": "12Я", **PERIOD},
        {"mode": "subjects", "class": "5А", "subject": "Магія", **PERIOD},
        {"mode": "щось", **PERIOD},
        {"mode": "school", "from": "2026-09-05", "to": "2026-09-01"},
        {"mode": "school"},
    ],
)
def test_bad_queries_are_400(client, query):
    r = client.get("/api/report", query_string=query)
    assert r.status_code == 400 and r.get_json()["error"]["code"] == "validation_error"


def test_settings_are_saved_and_change_the_report(client):
    data = client.get("/api/settings").get_json()
    assert data["settings"] == data["defaults"]
    assert data["defaults"]["remote"][0]["classes"] == ["9Б"]  # grades 9-11
    changed = {**data["settings"], "shelter": "yes"}
    assert client.put("/api/settings", json=changed).get_json()["settings"]["shelter"] == "yes"
    r = client.get("/api/report", query_string={"mode": "school", **PERIOD}).get_json()
    assert r["T"]["lost"] == 10  # only the way there, twice
    assert client.get("/api/settings").get_json()["defaults"]["shelter"] == "no"


@pytest.mark.parametrize(
    "change",
    [
        {"toShelter": 31}, {"toShelter": "5"}, {"shelter": "maybe"}, {"holidays": "x"},
        {"holidays": [{"name": "", "from": "2026-11-02", "to": "2026-11-01"}]},
        {"remote": [{"inPerson": 0, "remote": 5, "start": "2026-11-02", "end": "today",
                     "classes": ["9Б"]}]},
        {"remote": [{"inPerson": 5, "remote": 5, "start": "2026-11-02", "end": "today",
                     "classes": []}]},
    ],
)  # fmt: skip
def test_bad_settings_are_rejected_and_not_saved(client, change):
    before = client.get("/api/settings").get_json()["settings"]
    assert client.put("/api/settings", json={**before, **change}).status_code == 400
    assert client.get("/api/settings").get_json()["settings"] == before


def test_without_a_timetable_the_api_says_so(conn, tmp_path):
    app = create_app({"TESTING": True, "DATABASE_PATH": str(tmp_path / "dash.sqlite3")})
    r = app.test_client().get("/api/meta")
    assert r.status_code == 404 and "import-timetable" in r.get_json()["error"]["message"]
