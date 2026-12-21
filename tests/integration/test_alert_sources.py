"""Archives + alerts.in.ua -> coverage -> one consistent alert list for the school (м. Київ)."""

from datetime import UTC, datetime, timedelta

import pytest

from osvitni import create_app
from osvitni.alerts import repo, service
from osvitni.alerts.model import Alert, School
from osvitni.db import connect
from osvitni.migrate import DEFAULT_MIGRATIONS_DIR, upgrade


@pytest.fixture
def fresh_app(tmp_path):
    path = str(tmp_path / "sources.sqlite3")
    conn = connect(path)
    upgrade(conn, DEFAULT_MIGRATIONS_DIR)
    conn.close()
    app = create_app({"TESTING": True, "DATABASE_PATH": path, "ALERTS_IN_UA_TOKEN": ""})
    app.config["TEST_DB"] = path
    return app


def every_3h(start: datetime, end: datetime):
    t = start
    while t < end:
        yield t
        t += timedelta(hours=3)


def fmt(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M:%S+00:00")


def official_csv() -> str:
    head = "oblast,raion,hromada,level,started_at,finished_at,source,alert_level,alert_level_source"
    # Nationwide activity (another oblast) only 2 Sep 14:00 – 7 Sep 05:00 UTC, like the real gap.
    rows = [
        f"Харківська область,Харківський район,,raion,{fmt(t)},{fmt(t + timedelta(minutes=40))},"
        "official,,"
        for t in every_3h(datetime(2026, 9, 2, 14, tzinfo=UTC), datetime(2026, 9, 7, 5, tzinfo=UTC))
    ]
    rows.append("м. Київ,,,oblast,2026-09-03 06:00:00+00:00,2026-09-03 06:40:00+00:00,official,,")
    return "\n".join([head, *rows]) + "\n"


def volunteer_csv() -> str:
    head = "region,started_at,finished_at,naive,alert_level"
    rows = [
        f"Харківська область,{fmt(t)},{fmt(t + timedelta(minutes=30))},False,yellow"
        for t in every_3h(datetime(2026, 8, 31, tzinfo=UTC), datetime(2026, 12, 19, tzinfo=UTC))
    ]
    rows += [
        "Київ,2026-09-01 07:00:00+00:00,2026-09-01 07:30:00+00:00,True,",
        "Київ,2026-09-03 06:05:00+00:00,2026-09-03 06:50:00+00:00,False,yellow",  # official's day
        "Київ,2026-10-15 08:00:00+00:00,2026-10-15 09:10:00+00:00,False,red",
    ]
    return "\n".join([head, *rows]) + "\n"


def test_import_both_archives_and_build_the_school_list(fresh_app, tmp_path):
    (tmp_path / "off.csv").write_text(official_csv(), encoding="utf-8")
    (tmp_path / "vol.csv").write_text(volunteer_csv(), encoding="utf-8")
    runner = fresh_app.test_cli_runner()
    for name, file in (("official", "off.csv"), ("volunteer", "vol.csv")):
        res = runner.invoke(
            args=["import-archive", "--dataset", name, "--file", str(tmp_path / file)]
        )
        assert res.exit_code == 0, res.output
    assert "school 1" in res.output and "archive_volunteer (oblast)" in res.output

    conn = connect(fresh_app.config["TEST_DB"])
    try:
        days = {d.day.isoformat(): d.source for d in repo.school_alert_days(conn, 1)}
        assert days["2026-09-01"] == "archive_volunteer"
        assert days["2026-09-02"] == "archive_volunteer"  # official starts mid-day
        assert days["2026-09-03"] == "archive_official"
        assert days["2026-10-15"] == "archive_volunteer"
        assert days.get("2026-12-19") is None  # volunteer data ends there: no source

        alerts = [
            tuple(r)
            for r in repo.school_alerts(conn, 1, "2026-08-31T00:00:00Z", "2027-01-01T00:00:00Z")
        ]
        assert alerts == [
            ("2026-09-01T07:00:00Z", "2026-09-01T07:30:00Z", "", "archive_volunteer", 1),
            ("2026-09-03T06:00:00Z", "2026-09-03T06:40:00Z", "", "archive_official", 0),
            ("2026-10-15T08:00:00Z", "2026-10-15T09:10:00Z", "red", "archive_volunteer", 0),
        ]  # Kharkiv alerts never reach a Kyiv school
    finally:
        conn.close()


def test_import_without_dataset_rejects_a_file(fresh_app, tmp_path):
    (tmp_path / "x.csv").write_text("region\n", encoding="utf-8")
    res = fresh_app.test_cli_runner().invoke(
        args=["import-archive", "--file", str(tmp_path / "x.csv")]
    )
    assert res.exit_code != 0 and "--dataset" in res.output


def test_reimport_updates_an_alert_that_has_ended(fresh_app):
    conn = connect(fresh_app.config["TEST_DB"])
    try:
        active = Alert(
            "alerts_in_ua",
            "77",
            "м. Київ",
            "",
            "",
            "oblast",
            "2026-12-18T06:00:00Z",
            None,
            "yellow",
        )
        assert repo.insert_many(conn, [active]) == 1
        assert repo.insert_many(conn, [active]) == 0  # nothing changed
        ended = Alert(
            "alerts_in_ua",
            "77",
            "м. Київ",
            "",
            "",
            "oblast",
            "2026-12-18T06:00:00Z",
            "2026-12-18T07:00:00Z",
            "red",
        )
        assert repo.insert_many(conn, [ended]) == 1
        row = conn.execute(
            "SELECT finished_at, alert_level FROM alerts WHERE source_id = '77'"
        ).fetchone()
        assert tuple(row) == ("2026-12-18T07:00:00Z", "red")
    finally:
        conn.close()


def test_collect_alerts_in_ua_stores_alerts_and_coverage(fresh_app):
    calls, sleeps = [], []

    def fake_fetch(uid):
        calls.append(uid)
        return [{
            "id": 501, "location_title": "м. Київ", "location_type": "city", "location_oblast": "м. Київ",
            "started_at": "2026-12-15T07:00:00.000Z", "finished_at": "2026-12-15T07:50:00.000Z",
            "alert_type": "air_raid", "alert_level": "red",
        }]  # fmt: skip

    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    conn = connect(fresh_app.config["TEST_DB"])
    try:
        lines, failed = service.collect_alerts_in_ua(
            conn, now, "м. Київ", fetch=fake_fetch, sleep=sleeps.append
        )
        assert calls == [31] and sleeps == [] and failed == 0
        assert "1 new or changed" in lines[0]
        # A second download a few hours later extends the covered span instead of adding one.
        service.collect_alerts_in_ua(
            conn, now + timedelta(hours=3), "м. Київ", fetch=fake_fetch, sleep=sleeps.append
        )
        assert repo.get_coverage(conn, "alerts_in_ua", "м. Київ") == [
            ("2026-11-22T12:00:00Z", "2026-12-20T15:00:00Z")
        ]
        days = service.rebuild_school_alerts(
            conn, repo.get_school(conn, 1), now.date().replace(day=15), now.date().replace(day=15)
        )
        assert [(d.source, d.granularity) for d in days] == [("alerts_in_ua", "oblast")]
        assert [
            tuple(r)[:4]
            for r in repo.school_alerts(conn, 1, "2026-12-15T00:00:00Z", "2026-12-16T00:00:00Z")
        ] == [("2026-12-15T07:00:00Z", "2026-12-15T07:50:00Z", "red", "alerts_in_ua")]
    finally:
        conn.close()


def test_collect_skips_an_unknown_school_area_and_collects_the_rest(fresh_app):
    calls = []
    conn = connect(fresh_app.config["TEST_DB"])
    try:
        conn.execute("UPDATE schools SET oblast = 'Невідома область' WHERE id = 1")
        conn.commit()
        lines, failed = service.collect_alerts_in_ua(
            conn, datetime.now(UTC), "Волинська область",
            fetch=lambda uid: calls.append(uid) or [], sleep=lambda s: None,
        )  # fmt: skip
        assert lines[0] == "Невідома область: no alerts.in.ua UID known, skipped"
        assert calls == [8] and failed == 0
    finally:
        conn.close()


def test_collect_all_ukraine_school_first_and_survives_failures(fresh_app):
    from osvitni.errors import UpstreamError

    calls, sleeps = [], []

    def flaky(uid):
        calls.append(uid)
        if uid == 4:  # Вінницька область
            raise UpstreamError("alerts.in.ua відповів кодом 500 для регіону 4")
        return []

    conn = connect(fresh_app.config["TEST_DB"])
    try:
        lines, failed = service.collect_alerts_in_ua(
            conn, datetime.now(UTC), "all", fetch=flaky, sleep=sleeps.append
        )
        assert calls[0] == 31  # the school's oblast (м. Київ) first
        assert len(calls) == 27 and len(sleeps) == 26 and failed == 1
        assert any("Вінницька область: failed" in line for line in lines)
        covered = {o for _, o, *_ in repo.list_coverage(conn)}
        assert len(covered) == 26 and "Вінницька область" not in covered
    finally:
        conn.close()


def test_collect_stops_after_three_failures_in_a_row(fresh_app):
    from osvitni.errors import UpstreamError

    def down(uid):
        raise UpstreamError("alerts.in.ua недоступний: ConnectError")

    conn = connect(fresh_app.config["TEST_DB"])
    try:
        lines, failed = service.collect_alerts_in_ua(
            conn, datetime.now(UTC), "all", fetch=down, sleep=lambda s: None
        )
        assert failed == 3 and lines[-1].startswith("stopped after 3 failures")
    finally:
        conn.close()


def test_school_set_moves_the_school_and_rebuilds(fresh_app, tmp_path):
    (tmp_path / "off.csv").write_text(official_csv(), encoding="utf-8")
    runner = fresh_app.test_cli_runner()
    runner.invoke(
        args=["import-archive", "--dataset", "official", "--file", str(tmp_path / "off.csv")]
    )

    res = runner.invoke(args=["school", "regions", "--oblast", "Харківська область"])
    assert res.output.strip() == "Харківський район"

    res = runner.invoke(args=["school", "set", "--oblast", "Харківська область",
                              "--raion", "Харківський район", "--scope", "raion"])  # fmt: skip
    assert res.exit_code == 0, res.output
    assert "Харківська область / Харківський район · alert_scope=raion" in res.output
    assert "archive_official (raion)" in res.output  # 3–6 Sep have raion-level official data

    res = runner.invoke(args=["school", "show"])
    assert "school 1: Школа · Харківська область / Харківський район" in res.output

    conn = connect(fresh_app.config["TEST_DB"])
    try:
        n = conn.execute("SELECT COUNT(*) FROM school_alerts WHERE school_id = 1").fetchone()[0]
        assert n > 0  # now Kharkiv alerts count for the school
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--oblast", "Атлантида"], "Невідома область"),
        (["--oblast", "Харківська область", "--raion", "Нема такого"], "Невідомий район"),
        (["--oblast", "Харківська область", "--scope", "raion"], "вкажіть район"),
        (["--oblast", "м. Київ", "--hromada", "Щось"], "лише разом із районом"),
    ],
)
def test_school_set_rejects_bad_areas(fresh_app, tmp_path, args, message):
    (tmp_path / "off.csv").write_text(official_csv(), encoding="utf-8")
    runner = fresh_app.test_cli_runner()
    runner.invoke(
        args=["import-archive", "--dataset", "official", "--file", str(tmp_path / "off.csv")]
    )
    res = runner.invoke(args=["school", "set", *args])
    assert res.exit_code != 0 and message in res.output


def test_school_set_accepts_other_spellings(fresh_app):
    res = fresh_app.test_cli_runner().invoke(args=["school", "set", "--oblast", "Київ"])
    assert res.exit_code == 0 and "м. Київ" in res.output


def test_collect_alerts_without_token_fails_cleanly(fresh_app):
    res = fresh_app.test_cli_runner().invoke(args=["collect-alerts"])
    assert res.exit_code == 1
    assert "ALERTS_IN_UA_TOKEN" in res.output


def test_the_school_is_kyiv_city_by_default(fresh_app):
    conn = connect(fresh_app.config["TEST_DB"])
    try:
        assert repo.list_schools(conn) == [School(1, "Школа", "м. Київ", "", "", "oblast")]
    finally:
        conn.close()
