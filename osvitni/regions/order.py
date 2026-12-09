"""Ukrainian alphabetical ordering for region names. Pure.

Python's default string sort orders by code point, which puts І, Ї, Є before А (they live in a
different Unicode block). This key follows the Ukrainian alphabet instead, and files a city with
special status ("м. Київ") under its own name, right before "Київська область".
"""

ALPHABET = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"
_RANK = {ch: i for i, ch in enumerate(ALPHABET)}


def uk_key(name: str) -> tuple:
    text = name.lower().removeprefix("м. ").replace("ʼ", "").replace("'", "").replace("’", "")
    return tuple((_RANK.get(ch, len(ALPHABET) + ord(ch))) for ch in text)
