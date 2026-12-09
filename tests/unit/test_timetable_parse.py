"""Timetable parsing: separators, day spellings, header, errors."""

from datetime import time

import pytest

from osvitni.timetable.parse import TimetableError, parse_timetable


def test_parses_lines_with_header_and_mixed_separators():
    text = "день, початок, кінець, предмет\nПонеділок, 08:30, 09:15, Математика\nвт;9.25;10.10;Фізика\n5\t10:25\t11:10\tІсторія\n"
    lessons = parse_timetable(text)
    assert [(lesson.weekday, lesson.start, lesson.subject) for lesson in lessons] == [
        (0, time(8, 30), "Математика"),
        (1, time(9, 25), "Фізика"),
        (4, time(10, 25), "Історія"),
    ]


def test_apostrophe_variants_of_friday():
    for day in ("Пʼятниця", "П'ятниця", "Пт"):
        assert parse_timetable(f"{day}, 08:30, 09:15, Хімія")[0].weekday == 4


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Понеділок, 08:30, 09:15",
        "Понеділок, 08:30, 09:15, Математика\nБудь-коли, 09:00, 09:45, Фізика",
        "Понеділок, 09:15, 08:30, Математика",
        "Понеділок, 25:00, 26:00, Математика",
    ],
)
def test_rejects_bad_input(text):
    with pytest.raises(TimetableError):
        parse_timetable(text)


def test_grid_layout_with_lesson_numbers():
    from osvitni.timetable.parse import parse_table

    rows = [
        ["", "Понеділок", "Вівторок", "Середа"],
        ["1 урок 08:30-09:15", "Математика", "", "Хімія"],
        ["2 урок 9.25–10.10", "Фізика", "Біологія", "—"],
    ]
    lessons = parse_table(rows)
    assert [(lesson.weekday, lesson.start, lesson.subject) for lesson in lessons] == [
        (0, time(8, 30), "Математика"),
        (2, time(8, 30), "Хімія"),
        (0, time(9, 25), "Фізика"),
        (1, time(9, 25), "Біологія"),
    ]


def test_excel_cell_values_are_normalized():
    from datetime import datetime

    from osvitni.timetable.xlsx import _cell_text

    assert _cell_text(time(8, 30)) == "08:30"
    assert _cell_text(datetime(1899, 12, 30, 9, 15)) == "09:15"
    assert _cell_text(0.375) == "09:00"  # Excel fraction of a day
    assert _cell_text(1.0) == "1"


def test_groups_in_list_rows_and_in_one_grid_cell():
    from osvitni.timetable.parse import parse_table

    listed = parse_timetable(
        "Понеділок, 09:25, 10:10, Англійська мова (1 група)\n"
        "Понеділок, 09:25, 10:10, Англійська мова (2 група)\n"
        "Понеділок, 09:25, 10:10, Англійська мова (2 група)\n"  # duplicate row is dropped
    )
    assert [lesson.subject for lesson in listed] == [
        "Англійська мова (1 група)",
        "Англійська мова (2 група)",
    ]
    grid = parse_table(
        [
            ["", "Понеділок", "Вівторок"],
            ["09:25-10:10", "Англійська (1 група) / Англійська (2 група)", ""],
        ]
    )
    assert [lesson.subject for lesson in grid] == ["Англійська (1 група)", "Англійська (2 група)"]


def test_template_contains_english_groups():
    from osvitni.timetable.xlsx import parse_xlsx, template_bytes

    subjects = {lesson.subject for lesson in parse_xlsx(template_bytes())}
    assert {"Англійська мова (1 група)", "Англійська мова (2 група)"} <= subjects


def test_odd_even_week_marks_in_a_cell():
    from osvitni.timetable.parse import split_cell

    assert split_cell("Математика(п) Інформатика(н)") == [
        ("Математика", "even"),
        ("Інформатика", "odd"),
    ]
    assert split_cell("Англійська мова (1 група)(н) / Хімія") == [
        ("Англійська мова (1 група)", "odd"),
        ("Хімія", None),
    ]
    assert split_cell("Біологія (Н)") == [("Біологія", "odd")]


def test_template_is_a_weekday_grid_with_groups_and_alternating_weeks():
    from osvitni.timetable.xlsx import parse_xlsx, template_bytes

    lessons = parse_xlsx(template_bytes())
    tue_0925 = {(lesson.subject, lesson.parity) for lesson in lessons
                if lesson.weekday == 1 and lesson.start == time(9, 25)}  # fmt: skip
    assert tue_0925 == {("Математика", "even"), ("Інформатика", "odd")}
    assert {"Англійська мова (1 група)", "Англійська мова (2 група)"} <= {
        lesson.subject for lesson in lessons
    }
