"""The start screen, the dashboard and its API on a small uploaded school with known alerts."""

from datetime import UTC, date, datetime, time

import pytest

from osvitni import create_app
from osvitni.alerts import repo as alerts_repo
from osvitni.alerts.model import AlertDay, SchoolAlert
from osvitni.db import connect
from osvitni.migrate import DEFAULT_MIGRATIONS_DIR, upgrade
from osvitni.timetable.school import ClassLesson, SchoolClass, classes_to_json

PERIOD = {"from": "2026-09-01", "to": "2026-09-04"}
KYIV = {"oblast": "м. Київ", "raion": ""}


def lesson(weekday, no, subject):
    start, end = {1: (time(8, 30), time(9, 15)), 2: (time(9, 25), time(10, 10))}[no]
    return ClassLesson(weekday, no, start, end, subject)


@pytest.fixture
def conn(tmp_path):
    conn = connect(str(tmp_path / "dash.sqlite3"))
    upgrade(conn, DEFAULT_MIGRATIONS_DIR)
    yield conn
    conn.close()


CLASSES = classes_to_json(
    (
        SchoolClass("5А", 5, (lesson(1, 1, "Математика"), lesson(1, 2, "Здоров'я, безпека"))),
        SchoolClass("9Б", 9, (lesson(1, 1, "Хімія"), lesson(2, 1, "Математика"))),
    )
)


@pytest.fixture
def client(conn, tmp_path):
    # Tuesday 1 Sep, 08:31-09:15 Kyiv = the first lesson from its 2nd minute; Thursday has no source.
    alert = SchoolAlert(
        datetime(2026, 9, 1, 5, 31, tzinfo=UTC),
        datetime(2026, 9, 1, 6, 15, tzinfo=UTC),
        "red",
        ("x",),
    )
    days = [AlertDay(date(2026, 9, d), "x", "oblast") for d in (1, 2)]
    days.append(AlertDay(date(2026, 9, 3), None, None))
    alerts_repo.replace_school_alerts(conn, 1, [alert], days, datetime(2026, 9, 4, tzinfo=UTC))
    app = create_app({"TESTING": True, "DATABASE_PATH": str(tmp_path / "dash.sqlite3")})
    return app.test_client()


def ask(client, **extra):
    return client.post("/api/my-report", json={"classes": CLASSES, **KYIV, **PERIOD, **extra})


def defaults(client):
    return client.get("/api/meta").get_json()["defaults"]


def test_start_screen_has_only_the_upload_form(client):
    html = client.get("/").get_data(as_text=True)
    assert 'action="/dashboard"' in html and 'name="timetable_file"' in html
    assert 'value="м. Київ"' in html and '" selected' not in html  # the visitor picks the place
    assert "Без файлу" not in html and 'href="/dashboard' not in html and "/upload" not in html
    assert client.get("/static/js/start.js").status_code == 200


def test_dashboard_without_a_timetable_leads_to_the_start_screen(client):
    page = client.get("/dashboard")
    assert page.status_code == 302 and page.headers["Location"] == "/"


@pytest.mark.parametrize("path", ["/api/report?mode=school", "/api/settings"])
def test_no_built_in_school_in_the_api(client, path):
    assert client.get(path).status_code == 404


def test_meta(client):
    m = client.get("/api/meta").get_json()
    assert set(m) == {"today", "dataFrom", "defaults"} and m["defaults"]["remote"] == []


def test_school_report(client):
    r = ask(client).get_json()
    # Both classes lose lesson 1 (44 min); 5А's second lesson only 09:25 on: back by 09:20.
    assert r["T"]["lost"] == 88 and r["T"]["scheduled"] == 180
    assert r["L"] == {"ok": 2, "partial": 0, "full": 2, "total": 4}
    assert r["alerts"] == {"total": 1, "learn": 1, "out": 0} and r["days"] == {}
    assert r["alertsUntil"] == "04.09.2026 03:00"


def test_one_class_has_its_days(client):
    r = ask(client, only=["5А"]).get_json()
    slots = r["days"]["2026-09-01"]["slots"]
    assert [(x["no"], x["status"], x["lost"]) for x in slots] == [(1, "full", 44), (2, "ok", 0)]
    assert r["days"]["2026-09-01"]["alerts"] == [[511, 555]]


def test_subject_names_may_contain_commas(client):
    r = ask(client, only=["5А", "9Б"], subjects=["Здоров'я, безпека"]).get_json()
    assert [x["name"] for x in r["bySubj"]] == ["Здоров'я, безпека"] and r["alerts"]["learn"] == 0


@pytest.mark.parametrize(
    "change",
    [
        {"only": []}, {"only": ["12Я"]}, {"only": "5А"}, {"only": [5]},
        {"subjects": []}, {"subjects": ["Магія"]},
        {"from": "2026-09-05", "to": "2026-09-01"}, {"from": None},
        {"oblast": ""}, {"oblast": "Нема"}, {"raion": "Нема"}, {"settings": "x"},
    ],
)  # fmt: skip
def test_bad_requests_are_400(client, change):
    r = ask(client, **change)
    assert r.status_code == 400 and r.get_json()["error"]["code"] == "validation_error"


def test_settings_change_only_the_report_they_come_with(client, conn):
    changed = {**defaults(client), "shelter": "yes"}
    assert ask(client, settings=changed).get_json()["T"]["lost"] == 10  # the way there, twice
    assert ask(client).get_json()["T"]["lost"] == 88
    assert conn.execute("SELECT COUNT(*) FROM school_settings").fetchone()[0] == 0


def test_a_remote_model_may_name_classes_outside_the_view(client):
    model = {"inPerson": 1, "remote": 60, "start": "2026-08-31", "end": "2026-12-01",
             "classes": ["9Б"]}  # fmt: skip
    settings = {**defaults(client), "remote": [model]}
    for name, remote in (("9Б", True), ("5А", False)):
        r = ask(client, only=[name], settings=settings).get_json()
        assert r["days"]["2026-09-01"]["online"] is remote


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
def test_bad_settings_are_rejected(client, change):
    assert ask(client, settings={**defaults(client), **change}).status_code == 400
