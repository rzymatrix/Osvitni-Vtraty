"""Canonical oblast names. Pure.

Every source spells regions its own way ("Київ" in the volunteer archive, "м. Київ" in the official
one). Every parser passes names through `canonical_oblast`, so one region always has one name in the
database. The canonical spelling is the official archive's.
"""

from .order import uk_key

OBLASTS: tuple[str, ...] = tuple(
    sorted(
        (
            "Автономна Республіка Крим",
            "Вінницька область",
            "Волинська область",
            "Дніпропетровська область",
            "Донецька область",
            "Житомирська область",
            "Закарпатська область",
            "Запорізька область",
            "Івано-Франківська область",
            "Київська область",
            "Кіровоградська область",
            "Луганська область",
            "Львівська область",
            "Миколаївська область",
            "Одеська область",
            "Полтавська область",
            "Рівненська область",
            "Сумська область",
            "Тернопільська область",
            "Харківська область",
            "Херсонська область",
            "Хмельницька область",
            "Черкаська область",
            "Чернівецька область",
            "Чернігівська область",
            "м. Київ",
            "м. Севастополь",
        ),
        key=uk_key,
    )
)

_ALIASES = {
    "київ": "м. Київ",
    "м.київ": "м. Київ",
    "kyiv": "м. Київ",
    "kyiv city": "м. Київ",
    "севастополь": "м. Севастополь",
    "м.севастополь": "м. Севастополь",
    "ар крим": "Автономна Республіка Крим",
    "крим": "Автономна Республіка Крим",
}
_BY_KEY = {name.lower(): name for name in OBLASTS}


def canonical_oblast(name: str) -> str:
    """The canonical spelling of an oblast name; an unknown name comes back trimmed, unchanged."""
    text = " ".join(name.split())
    key = text.lower().replace("’", "'").replace("ʼ", "'")
    return _BY_KEY.get(key) or _ALIASES.get(key) or text


def is_oblast(name: str) -> bool:
    return canonical_oblast(name) in OBLASTS
