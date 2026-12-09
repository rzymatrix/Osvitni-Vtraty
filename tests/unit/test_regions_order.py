"""Ukrainian alphabetical order for the region picker."""

from osvitni.regions.order import uk_key


def test_ukrainian_letters_sort_in_alphabet_order_and_kyiv_city_sits_by_kyiv_oblast():
    names = [
        "Черкаська область", "м. Київ", "Івано-Франківська область", "Київська область",
        "Вінницька область", "Запорізька область", "Кіровоградська область", "Волинська область",
    ]  # fmt: skip
    assert sorted(names, key=uk_key) == [
        "Вінницька область",
        "Волинська область",
        "Запорізька область",
        "Івано-Франківська область",
        "м. Київ",
        "Київська область",
        "Кіровоградська область",
        "Черкаська область",
    ]
