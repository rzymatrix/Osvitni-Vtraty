import pytest

from osvitni.alerts.sources.alerts_in_ua import OBLAST_UIDS, collection_order
from osvitni.regions.names import OBLASTS, canonical_oblast, is_oblast


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Київ", "м. Київ"),
        ("м. Київ", "м. Київ"),
        ("  Харківська   область ", "Харківська область"),
        ("харківська область", "Харківська область"),
        ("АР Крим", "Автономна Республіка Крим"),
        ("Kyiv city", "м. Київ"),
        ("Невідома", "Невідома"),
    ],
)
def test_canonical_oblast(raw, expected):
    assert canonical_oblast(raw) == expected


def test_all_regions_are_listed_once_and_have_an_alerts_in_ua_uid():
    assert len(OBLASTS) == 27 == len(set(OBLASTS))
    assert set(OBLAST_UIDS) == set(OBLASTS)
    assert len(set(OBLAST_UIDS.values())) == 27
    assert is_oblast("Київ") and not is_oblast("Атлантида")


def test_collection_order_puts_schools_first():
    order = collection_order("all", ["м. Київ", "Київська область"])
    assert order[:2] == ["м. Київ", "Київська область"] and len(order) == 27


def test_collection_order_with_a_list_still_includes_schools():
    assert collection_order("Харківська область, Київ", ["Львівська область"]) == [
        "Львівська область", "Харківська область", "м. Київ"
    ]  # fmt: skip
