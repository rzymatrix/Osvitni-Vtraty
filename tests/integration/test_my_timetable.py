"""«Мій розклад»: a visitor's own file, read and counted without being stored."""

import csv
import io
import json

import pytest
from openpyxl import Workbook
from test_dashboard_api import KYIV, PERIOD, client, conn  # noqa: F401  (fixtures)

from osvitni.alerts import repo as alerts_repo
from osvitni.alerts.model import Alert
from osvitni.timetable.xlsx import read_rows

CSV = """Вівторок, 08:30, 09:15, Математика
Вівторок, 09:25, 10:10, Англійська мова (1 група) / Фізика (2 група)
Середа, 08:30, 09:15, Історія
"""


FORM = {"oblast": "м. Київ", "raion": "__whole__"}


def post(client, text, name="rozklad.csv"):  # noqa: F811
    raw = text if isinstance(text, bytes) else text.encode()
    return client.post("/dashboard", data={**FORM, "timetable_file": (io.BytesIO(raw), name)})


def upload(client, text, name="rozklad.csv"):  # noqa: F811
    return embedded(post(client, text, name))


def report(client, lessons, **extra):  # noqa: F811
    return client.post("/api/my-report", json={"lessons": lessons, **KYIV, **PERIOD, **extra})


def stored(conn):  # noqa: F811
    return conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0]


def test_own_file_gives_a_report_and_is_not_stored(client, conn):  # noqa: F811
    mine = upload(client, CSV)
    assert mine["name"] == "rozklad.csv" and mine["groups"] == ["1", "2"] and mine["sexes"] == []
    r = report(client, mine["lessons"]).get_json()
    # Tuesday's first lesson is under the alert from its 2nd minute; the parallel groups are one slot.
    assert r["T"]["lost"] == 44 and r["T"]["scheduled"] == 135 and r["L"]["total"] == 3
    slots = r["days"]["2026-09-01"]["slots"]
    assert [(x["no"], x["subjects"]) for x in slots] == [
        (1, ["Математика"]), (2, ["Англійська мова", "Фізика"]),
    ]  # fmt: skip
    assert stored(conn) == 0


def test_only_the_chosen_group_is_counted(client):  # noqa: F811
    lessons = upload(client, CSV)["lessons"]
    r = report(client, lessons, group="2").get_json()
    assert {x["name"] for x in r["bySubj"]} == {"Математика", "Фізика", "Історія"}


def test_remote_days_of_one_class(client):  # noqa: F811
    model = {"inPerson": 1, "remote": 60, "start": "2026-08-31", "end": "2026-12-01",
             "classes": ["Мій розклад"]}  # fmt: skip
    lessons = upload(client, CSV)["lessons"]
    settings = client.get("/api/meta").get_json()["defaults"]
    for models, remote in (([model], True), ([], False)):
        r = report(client, lessons, settings={**settings, "remote": models}).get_json()
        assert r["days"]["2026-09-01"]["online"] is remote


def test_other_bells_are_numbered_in_order(client):  # noqa: F811
    text = "Вівторок, 10:00, 10:45, Хімія\nВівторок, 08:00, 08:45, Фізика"
    r = report(client, upload(client, text)["lessons"]).get_json()
    slots = r["days"]["2026-09-01"]["slots"]
    assert [(x["no"], x["subjects"][0]) for x in slots] == [(1, "Фізика"), (2, "Хімія")]


def test_the_template_can_be_uploaded_back(client):  # noqa: F811
    mine = upload(client, client.get("/template.xlsx").data, "my.xlsx")
    assert mine["groups"] == ["1", "2"] and [x["id"] for x in mine["sexes"]] == ["boys", "girls"]
    assert report(client, mine["lessons"], group="1", sex="girls").status_code == 200


def school_file(*classes) -> bytes:
    """The school program's layout; each class has Tuesday's lesson 1 with the given subject."""
    wb = Workbook()
    wb.active.append(["Розклад"])
    for name, subject in classes:
        wb.active.append([f"Клас - {name}"])
        wb.active.append(["#", "Час", "Понеділок", "", "Вівторок", ""])
        wb.active.append(["", "", "Предмет", "Каб.", "Предмет", "Каб."])
        wb.active.append(["1", "8:30 - 9:15", "", "", subject, "12"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


SCHOOL = school_file(("7Я", "Хімія"), ("8Я", "Фізика"))


def test_whole_school_file(client, conn):  # noqa: F811
    mine = upload(client, SCHOOL, "school.xlsx")
    assert [c["name"] for c in mine["classes"]] == ["7Я", "8Я"] and "lessons" not in mine
    r = report(client, None, classes=mine["classes"]).get_json()
    assert r["classes"] == 2 and r["T"]["lost"] == 88 and r["days"] == {}
    assert {x["id"] for x in r["byCls"]} == {"7Я", "8Я"}
    one = report(client, None, classes=mine["classes"], only=["8Я"]).get_json()
    assert one["T"]["lost"] == 44 and [x["name"] for x in one["bySubj"]] == ["Фізика"]
    assert report(client, None, classes=mine["classes"], only=["5А"]).status_code == 400
    assert stored(conn) == 0


def school():
    return io.BytesIO(SCHOOL), "s.xlsx"


def embedded(page):
    """The timetable inside a dashboard page."""
    html = page.get_data(as_text=True)
    return json.loads(
        html.split('id="mine-data" type="application/json">')[1].split("</script>")[0]
    )


@pytest.mark.parametrize(
    ("file", "kind"), [((SCHOOL, "s.xlsx"), "classes"), ((CSV.encode(), "a.csv"), "lessons")]
)
def test_start_form_opens_the_dashboard_and_detects_the_kind(client, file, kind):  # noqa: F811
    raw, name = file
    form = {"oblast": "м. Київ", "raion": "__whole__", "timetable_file": (io.BytesIO(raw), name)}
    page = client.post("/dashboard", data=form)
    assert page.status_code == 200 and page.headers["Cache-Control"] == "no-store"
    assert "Set-Cookie" not in page.headers
    mine = embedded(page)
    assert mine["name"] == name and mine[kind] and mine["oblast"] == "м. Київ"


@pytest.mark.parametrize(
    ("change", "message"),
    [({"timetable_file": (b"x", "a.csv")}, "потрібно 4 значення"), ({}, "Завантажте файл"),
     ({"oblast": "Нема"}, "Оберіть область")],
)  # fmt: skip
def test_start_form_errors_stay_on_the_start_screen(client, change, message):  # noqa: F811
    form = {"oblast": "м. Київ", "raion": "__whole__", **change}
    if "timetable_file" in form:
        form["timetable_file"] = (io.BytesIO(form["timetable_file"][0]), "a.csv")
    page = client.post("/dashboard", data=form, content_type="multipart/form-data")
    html = page.get_data(as_text=True)
    assert page.status_code == 400 and message in html and 'id="start-form"' in html


def test_whole_school_in_another_raion(client, conn):  # noqa: F811
    def alert(i, raion, start, end):
        return Alert("archive_official", str(i), "Тестова область", raion, "", "raion", start, end)

    alerts = [
        alert(1, "Тестовий район", "2026-09-01T05:40:00Z", "2026-09-01T05:50:00Z"),
        alert(2, "Інший район", "2026-09-01T06:00:00Z", "2026-09-01T06:10:00Z"),
    ]
    alerts_repo.insert_many(conn, alerts)
    span = ("2026-08-30T00:00:00Z", "2026-09-10T00:00:00Z")
    alerts_repo.replace_coverage(conn, "archive_official", "", [span])
    form = {"oblast": "Тестова область", "raion": "Тестовий район"}
    page = client.post("/report", data={**form, "timetable_file": school()})
    assert page.status_code == 200
    assert embedded(client.post("/dashboard", data={**form, "timetable_file": school()}))
    record = embedded(page)
    assert (record["oblast"], record["raion"]) == ("Тестова область", "Тестовий район")
    r = report(client, None, **record).get_json()
    # A 10 min alert (5 of them on the way there) + 5 back, for both classes; only this raion.
    assert r["T"]["lost"] == 30 and r["alerts"]["total"] == 1
    assert report(client, None, **{**record, "raion": "Нема"}).status_code == 400


@pytest.mark.parametrize(
    ("text", "name"),
    [("", "a.csv"), ("абракадабра", "a.csv"), (b"\xff\xfe\x00", "a.csv"), ("x", "a.xls"),
     ("x", "a.xlsx"), ("x" * 1_000_001, "a.csv"),
     ("Понеділок, 08:30, 09:15, " + "я" * 201, "a.csv")],
)  # fmt: skip
def test_bad_files_are_400(client, text, name):  # noqa: F811
    page = post(client, text, name)
    assert page.status_code == 400 and 'id="start-form"' in page.get_data(as_text=True)


@pytest.mark.parametrize(
    "change",
    [{"lessons": None}, {"lessons": [[1, "x", "y", "z", None]]}, {"only": ["12Я"]},
     {"classes": "x"}, {"classes": [{"name": "5А", "grade": 5, "lessons": [[1, 2]]}]}, {"from": None},
     {"from": "2026-09-05"}, {"lessons": [[5, "08:30", "09:15", "Хімія", None]]}],
)  # fmt: skip
def test_bad_report_requests_are_400(client, change):  # noqa: F811
    good = [[1, "08:30", "09:15", "Хімія", None]]
    assert report(client, **{"lessons": good, **change}).status_code == 400
    assert client.post("/api/my-report", data="x").status_code == 400


def as_csv(xlsx: bytes, delimiter: str, encoding: str) -> bytes:
    """What Excel writes: characters missing from the encoding become "?"."""
    out = io.StringIO()
    csv.writer(out, delimiter=delimiter).writerows(read_rows(xlsx))
    return out.getvalue().encode(encoding, "replace")


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1251", "utf-16"])
@pytest.mark.parametrize("delimiter", [",", ";", "\t"])
def test_csv_gives_the_same_lessons_as_xlsx(client, delimiter, encoding):  # noqa: F811
    template = client.get("/template.xlsx").data
    for xlsx, key in ((template, "lessons"), (SCHOOL, "classes")):
        mine = upload(client, as_csv(xlsx, delimiter, encoding), "my.csv")
        assert mine[key] == upload(client, xlsx, "my.xlsx")[key]
