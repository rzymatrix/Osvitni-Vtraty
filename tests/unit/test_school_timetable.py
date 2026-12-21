"""The school program's export: all classes on one sheet, groups, odd / even weeks."""

from datetime import time

import pytest

from osvitni.timetable.parse import TimetableError
from osvitni.timetable.school import full_name, parse_school_table, read_cell


def block(name, *lessons):
    """Rows of one class; a lesson is (no, time, monday cell lines, tuesday cell lines)."""
    rows = [
        [f"Клас - {name}"],
        ["#", "Час", "Понеділок", "", "Вівторок", ""],
        ["", "", "Предмет", "Каб.", "Предмет", "Каб."],
    ]
    for no, hours, mon, tue in lessons:
        for i in range(max(len(mon), len(tue), 1)):
            rows.append([
                no if i == 0 else "", hours if i == 0 else "",
                mon[i] if i < len(mon) else "", "101" if mon and i == 0 else "",
                tue[i] if i < len(tue) else "", "",
            ])  # fmt: skip
    return [*rows, ["(н) - непарний тиждень"], ["(п) - парний тиждень;"], [""]]


ROWS = [
    ["Розклад для класів з 02 листопада 2026"], [""],
    *block(
        "5А",
        ("1", "8:30 - 9:15", ["Фізична культур", "Іваненко І. І."], ["Математика", "Петренко П. П."]),
        ("2", "9:25 - 10:10", ["Англійська мова", "Коваль К. К.", "Українська мова", "Бойко Б. Б."], []),
    ),
    *block(
        "10Є",
        ("1", "8:30 - 9:15", ["Хімія", "Ткач Т. Т.(н)", "Географія", "Мороз М. М.(п)"], []),
        ("2", "9:25 - 10:10", [], ["Година спілкува", "Лис Л. Л.(п)"]),
    ),
]  # fmt: skip


def test_reads_every_class_with_groups_and_parity():
    t = parse_school_table(ROWS)
    assert t.title == "Розклад для класів з 02 листопада 2026"
    assert [(c.name, c.grade) for c in t.classes] == [("5А", 5), ("10Є", 10)]
    got = [(x.weekday, x.no, x.subject, x.parity) for x in t.classes[0].lessons]
    assert got == [
        (0, 1, "Фізична культура", None),
        (0, 2, "Англійська мова", None),
        (0, 2, "Українська мова", None),
        (1, 1, "Математика", None),
    ]
    got = [(x.weekday, x.no, x.subject, x.parity) for x in t.classes[1].lessons]
    assert got == [
        (0, 1, "Хімія", "odd"),
        (0, 1, "Географія", "even"),
        (1, 2, "Година спілкування", "even"),
    ]
    first = t.classes[0].lessons[0]
    assert (first.start, first.end) == (time(8, 30), time(9, 15))


def test_teachers_never_reach_the_timetable():
    subjects = {x.subject for c in parse_school_table(ROWS).classes for x in c.lessons}
    assert not any("." in s for s in subjects)


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (["", ""], []),
        (["Інформатика", "Коваль К. К.", "Інформатика", "Лис Л."], [("Інформатика", None)]),
        (["", "Інформатика", "Коваль К. К."], [("Інформатика", None)]),  # shifted down in the file
        (["Англійська спец\nКоваль К.К."], [("Англійська мова (спецкурс)", None)]),
        (["Технології", "ВАКАНСІЯ"], [("Технології", None)]),
        (["Фізика", "ВАКАНСІЯ(п)"], [("Фізика", "even")]),
    ],
)
def test_cells(lines, expected):
    assert read_cell(lines) == expected


def test_unknown_names_stay_as_written():
    assert full_name("Астрономія") == "Астрономія"


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([["щось"]], "жодного класу"),
        ([["Клас - 5А"], ["без днів"]], "днями тижня"),
        ([*ROWS, *ROWS], "двічі"),
        (block("5А", ("1", "вранці", ["Хімія"], [])), "некоректний час"),
    ],
)
def test_bad_files_get_a_clear_message(rows, message):
    with pytest.raises(TimetableError, match=message):
        parse_school_table(rows)
