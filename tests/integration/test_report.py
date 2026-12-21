"""Import a tiny archive CSV, then request a loss report through the web form."""

from osvitni.alerts import repo
from osvitni.alerts.sources.archive import parse_rows
from osvitni.db import connect


def _csv_file(text: str):
    import io

    return (io.BytesIO(text.encode("utf-8")), "rozklad.csv")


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

    page = client.get("/upload").get_data(as_text=True)
    assert "Тестова область" in page

    resp = client.post(
        "/report",
        data={
            "oblast": "Тестова область",
            "raion": "Тестовий район",
            "timetable_file": _csv_file("Понеділок, 08:30, 09:15, Математика"),
        },
        content_type="multipart/form-data",
    )
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    # Raion 06:45–07:05 + oblast 06:50–07:00 merge to 20 min; other raion / hromada ignored.
    assert '"lostHours": [0.33]' in html  # top-5: 20 min
    assert "Топ-5 найвразливіших предметів" in html


def test_report_rejects_unknown_region(client):
    resp = client.post("/report", data={"oblast": "Нема", "raion": "Нема"})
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
            "timetable_file": _csv_file("Понеділок, 08:30, 09:15, Математика"),
        },
        content_type="multipart/form-data",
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
    assert len(parse_xlsx(resp.data)) == 41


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


def test_missing_file_asks_for_upload(app, client):
    conn = connect(app.config["DATABASE_PATH"])
    try:
        repo.insert_many(conn, parse_rows(CSV.splitlines()))
    finally:
        conn.close()
    resp = client.post("/report", data={"oblast": "Тестова область", "raion": "Тестовий район"})
    assert resp.status_code == 400
    assert "Завантажте файл розкладу" in resp.get_data(as_text=True)


def test_home_page_has_no_text_paste_or_period_picker(client):
    html = client.get("/upload").get_data(as_text=True)
    assert 'name="timetable"' not in html
    assert 'name="date_from"' not in html
    assert "київський" not in html
    assert "theme-toggle" in html


def test_report_filters_groups_and_sexes_without_reupload(app, client):
    import json
    import re
    from html import unescape

    conn = connect(app.config["DATABASE_PATH"])
    try:
        repo.insert_many(conn, parse_rows(CSV.splitlines()))
    finally:
        conn.close()
    timetable = (
        "Понеділок, 08:30, 09:15, Англійська мова (1 група) / Англійська мова (2 група)\n"
        "Понеділок, 09:25, 10:10, Технології (хл) Технології (дв)\n"
    )
    base = {"oblast": "Тестова область", "raion": "Тестовий район"}
    resp = client.post("/report", data={**base, "timetable_file": _csv_file(timetable)},
                       content_type="multipart/form-data")  # fmt: skip
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'name="group" value="1"' in html and 'name="sex" value="girls"' in html
    # "Разом" by default: groups and boys/girls are summed into one subject each
    assert "<span>Англійська мова</span>" in html and "<span>Технології</span>" in html
    assert "(1 група)</span>" not in html and "(хлопці)</span>" not in html
    lessons = unescape(re.search(r'name="lessons" value="([^"]*)"', html).group(1))
    assert len(json.loads(lessons)) == 4

    resp = client.post("/report", data={**base, "lessons": lessons, "group": "2", "sex": "boys"})
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Англійська мова (2 група)" in html and "Технології (хлопці)" in html
    assert "Англійська мова (1 група)</span>" not in html
    assert "Технології (дівчата)</span>" not in html
    assert 'value="2" checked' in html

    # the page reopens on the tab / subject the user was on (rendered by the server)
    resp = client.post("/report", data={**base, "lessons": lessons, "group": "all",
                                        "view_tab": "tab-subjects",
                                        "view_subject": "Англійська мова (2 група)",
                                        "view_unit": "months"})  # fmt: skip
    html = resp.get_data(as_text=True)
    assert 'id="tab-subjects" aria-controls="panel-subjects" aria-selected="true"' in html
    assert 'id="panel-overview" aria-labelledby="tab-overview" hidden' in html
    assert 'data-name="Англійська мова" >' in html  # merged subject is the open one
    assert 'data-unit="months" aria-pressed="true"' in html

    bad = client.post("/report", data={**base, "lessons": "[[1]]"})
    assert bad.status_code == 400


def test_kyiv_city_and_kyiv_oblast_alerts_do_not_mix(app, client):
    """м. Київ is its own region: Kyiv-oblast alerts don't count for the city, and back."""
    csv = (
        "oblast,raion,hromada,level,started_at,finished_at,source,alert_level,alert_level_source\n"
        "м. Київ,,,oblast,2026-12-07 06:40:00+00:00,2026-12-07 06:50:00+00:00,official,,\n"
        "Київська область,,,oblast,2026-12-07 06:30:00+00:00,2026-12-07 07:15:00+00:00,official,,\n"
        "Київська область,Бучанський район,,raion,2026-12-07 06:30:00+00:00,2026-12-07 07:15:00+00:00,official,,\n"
        "Київська область,Броварський район,,raion,2026-12-07 06:35:00+00:00,2026-12-07 06:50:00+00:00,official,,\n"
    )
    conn = connect(app.config["DATABASE_PATH"])
    try:
        repo.insert_many(conn, parse_rows(csv.splitlines()))
        day = ("2026-12-07T00:00:00Z", "2026-12-08T00:00:00Z")
        city = repo.alerts_for_raion(conn, "м. Київ", "", *day)
        brovary = repo.alerts_for_raion(conn, "Київська область", "Броварський район", *day)
    finally:
        conn.close()
    assert city == [("2026-12-07T06:40:00Z", "2026-12-07T06:50:00Z")]
    # Brovary: its own raion alert + the whole-oblast one, never the city's
    assert sorted(brovary) == [
        ("2026-12-07T06:30:00Z", "2026-12-07T07:15:00Z"),
        ("2026-12-07T06:35:00Z", "2026-12-07T06:50:00Z"),
    ]

    lesson = _csv_file("Понеділок, 08:30, 09:15, Математика")  # 06:30–07:15 UTC on 07.12
    resp = client.post(
        "/report",
        data={"oblast": "м. Київ", "raion": "__whole__", "timetable_file": lesson},
        content_type="multipart/form-data",
    )
    assert '"lostHours": [0.17]' in resp.get_data(as_text=True)  # 10 city minutes only


def test_period_block_gets_daily_data_and_keeps_the_chosen_range(app, client):
    import json
    import re

    conn = connect(app.config["DATABASE_PATH"])
    try:
        repo.insert_many(conn, parse_rows(CSV.splitlines()))
    finally:
        conn.close()
    base = {"oblast": "Тестова область", "raion": "Тестовий район"}
    resp = client.post(
        "/report",
        data={**base, "view_period": "range|2026-12-01|2026-12-08",
              "timetable_file": _csv_file("Понеділок, 08:30, 09:15, Математика")},
        content_type="multipart/form-data",
    )  # fmt: skip
    html = resp.get_data(as_text=True)
    data = json.loads(
        re.search(r'id="chart-data" type="application/json">(.*?)</script>', html).group(1)
    )
    monday = [d for d in data["daily"]["days"] if d[0] == "2026-12-07"]
    assert monday == [["2026-12-07", 45, 20.0]]
    assert data["daily"]["lessons"]["2026-12-07"] == [["08:30", "Математика", 45, 20.0]]
    assert 'data-state="range|2026-12-01|2026-12-08"' in html

    bad = client.post(
        "/report",
        data={**base, "view_period": '"><script>',
              "timetable_file": _csv_file("Понеділок, 08:30, 09:15, Математика")},
        content_type="multipart/form-data",
    )  # fmt: skip
    assert 'data-state=""' in bad.get_data(as_text=True)
