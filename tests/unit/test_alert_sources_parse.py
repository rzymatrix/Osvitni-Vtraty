from osvitni.alerts.sources import alerts_in_ua, volunteer

VOLUNTEER_CSV = """region,started_at,finished_at,naive,alert_level
Київ,2026-09-01 05:00:00+00:00,2026-09-01 05:30:00+00:00,True,
Харківська область,2026-10-02 06:10:00+00:00,2026-10-02 07:00:00+00:00,False,red
,2026-10-02 06:10:00+00:00,2026-10-02 07:00:00+00:00,False,red
"""


def test_volunteer_rows_become_oblast_alerts():
    rows = list(volunteer.parse_rows(VOLUNTEER_CSV.splitlines()))
    assert len(rows) == 2  # the row without a region is skipped
    kyiv, kharkiv = rows
    assert (kyiv.source, kyiv.oblast, kyiv.level, kyiv.raion) == (
        "archive_volunteer", "м. Київ", "oblast", ""
    )  # fmt: skip
    assert (kyiv.started_at, kyiv.finished_at) == ("2026-09-01T05:00:00Z", "2026-09-01T05:30:00Z")
    assert kyiv.end_estimated is True and kyiv.alert_level == ""
    assert kharkiv.end_estimated is False and kharkiv.alert_level == "red"
    again = list(volunteer.parse_rows(VOLUNTEER_CSV.splitlines()))
    assert [a.source_id for a in again] == [a.source_id for a in rows]  # stable dedup key


def api_alert(**kw):
    base = {
        "id": 1, "location_title": "м. Київ", "location_type": "city",
        "started_at": "2026-12-01T06:00:00.000Z", "finished_at": "2026-12-01T06:45:00.000Z",
        "alert_type": "air_raid", "location_oblast": "м. Київ", "location_raion": "",
        "alert_level": "yellow",
    }  # fmt: skip
    return {**base, **kw}


def test_alerts_in_ua_maps_locations_and_keeps_air_raids_only():
    items = [
        api_alert(),
        api_alert(id=2, location_type="raion", location_title="Бучанський район",
                  location_oblast="Київська область", alert_level="red"),
        api_alert(id=3, location_type="hromada", location_title="Ірпінська територіальна громада",
                  location_oblast="Київська область", location_raion="Бучанський район"),
        api_alert(id=4, alert_type="artillery_shelling"),
        api_alert(id=5, location_type="unknown"),
        api_alert(id=6, finished_at=None),
    ]  # fmt: skip
    out = list(alerts_in_ua.parse_alerts(items))
    assert [a.source_id for a in out] == ["1", "2", "3", "6"]
    city, raion, hromada, active = out
    assert (city.oblast, city.level, city.raion) == ("м. Київ", "oblast", "")
    assert (city.started_at, city.finished_at) == ("2026-12-01T06:00:00Z", "2026-12-01T06:45:00Z")
    assert (raion.oblast, raion.level, raion.raion, raion.alert_level) == (
        "Київська область", "raion", "Бучанський район", "red"
    )  # fmt: skip
    assert (hromada.level, hromada.raion, hromada.hromada) == (
        "hromada", "Бучанський район", "Ірпінська територіальна громада"
    )  # fmt: skip
    assert active.finished_at is None
    assert all(a.source == "alerts_in_ua" for a in out)
