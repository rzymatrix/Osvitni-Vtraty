"""Import a tiny archive CSV, then request a loss report through the web form."""

from osvitni.alerts import repo
from osvitni.alerts.sources.archive import parse_rows
from osvitni.db import connect

CSV = """oblast,raion,hromada,level,started_at,finished_at,source,alert_level,alert_level_source
Тестова область,Тестовий район,,raion,2026-12-07 06:45:00+00:00,2026-12-07 07:05:00+00:00,official,red,official
Тестова область,,,oblast,2026-12-07 06:50:00+00:00,2026-12-07 07:00:00+00:00,official,,
Тестова область,Інший район,,raion,2026-12-07 06:30:00+00:00,2026-12-07 07:15:00+00:00,official,,
Тестова область,Тестовий район,Громада,hromada,2026-12-07 06:30:00+00:00,2026-12-07 07:15:00+00:00,official,,
"""


def test_import_is_idempotent_and_report_renders(app, client):
    conn = connect(app.config["DATABASE_PATH"])
    try:
        assert repo.insert_many(conn, parse_rows(CSV.splitlines())) == 4
        assert repo.insert_many(conn, parse_rows(CSV.splitlines())) == 0
    finally:
        conn.close()

    page = client.get("/").get_data(as_text=True)
    assert "Тестова область" in page

    resp = client.post(
        "/report",
        data={
            "oblast": "Тестова область",
            "raion": "Тестовий район",
            "date_from": "2026-12-07",
            "date_to": "2026-12-13",
            "timetable": "Понеділок, 08:30, 09:15, Математика",
        },
    )
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    # Raion 06:45–07:05 + oblast 06:50–07:00 merge to 20 min; other raion / hromada ignored.
    assert '"lostHours": [0.33]' in html  # top-5: 20 min
    assert "Топ-5 найвразливіших предметів" in html


def test_report_rejects_unknown_region(client):
    resp = client.post("/report", data={"oblast": "Нема", "raion": "Нема", "timetable": "x"})
    assert resp.status_code == 400
    assert "Оберіть область і район" in resp.get_data(as_text=True)


def test_city_without_raions_is_selectable(app, client):
    csv = (
        "oblast,raion,hromada,level,started_at,finished_at,source,alert_level,alert_level_source\n"
        "м. Тестове,,,oblast,2026-12-07 06:45:00+00:00,2026-12-07 07:00:00+00:00,official,,\n"
    )
    conn = connect(app.config["DATABASE_PATH"])
    try:
        repo.insert_many(conn, parse_rows(csv.splitlines()))
        assert repo.Region("м. Тестове", "") in repo.list_regions(conn)
    finally:
        conn.close()
    resp = client.post(
        "/report",
        data={
            "oblast": "м. Тестове",
            "raion": "__whole__",
            "date_from": "2026-12-07",
            "date_to": "2026-12-07",
            "timetable": "Понеділок, 08:30, 09:15, Математика",
        },
    )
    assert resp.status_code == 200
    assert '"lostHours": [0.25]' in resp.get_data(as_text=True)


def _xlsx(rows) -> bytes:
    import io

    from openpyxl import Workbook

    wb = Workbook()
    for row in rows:
        wb.active.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_template_download_is_a_parseable_workbook(client):
    from osvitni.timetable.xlsx import parse_xlsx

    resp = client.get("/template.xlsx")
    assert resp.status_code == 200
    assert "spreadsheetml" in resp.headers["Content-Type"]
    assert len(parse_xlsx(resp.data)) == 5


def test_report_accepts_excel_grid_upload(app, client):
    import io
    from datetime import time

    conn = connect(app.config["DATABASE_PATH"])
    try:
        repo.insert_many(conn, parse_rows(CSV.splitlines()))
    finally:
        conn.close()
    data = _xlsx(
        [
            ["Урок", "Понеділок", "Вівторок"],
            [time(8, 30).strftime("%H:%M") + "–09:15", "Математика", "Фізика"],
        ]
    )
    resp = client.post(
        "/report",
        data={
            "oblast": "Тестова область",
            "raion": "Тестовий район",
            "date_from": "2026-12-07",
            "date_to": "2026-12-13",
            "timetable_file": (io.BytesIO(data), "rozklad.xlsx"),
        },
        content_type="multipart/form-data",
    )
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "rozklad.xlsx" in html and "Фізика" in html


def test_old_xls_is_rejected_with_message(client):
    import io

    resp = client.post(
        "/report",
        data={"timetable_file": (io.BytesIO(b"x"), "old.xls")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
