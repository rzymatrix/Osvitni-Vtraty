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


def test_boys_and_girls_marks_make_separate_subjects():
    from osvitni.timetable.parse import split_cell

    assert split_cell("Технології (хл) Технології (дв)") == [
        ("Технології (хлопці)", None),
        ("Технології (дівчата)", None),
    ]
    assert split_cell("Фізкультура (хл)(п) Фізкультура (ДВ) (н)") == [
        ("Фізкультура (хлопці)", "even"),
        ("Фізкультура (дівчата)", "odd"),
    ]


def test_lesson_group_and_sex_and_select():
    from osvitni.timetable.model import Lesson, select

    t1, t2 = time(8, 30), time(9, 15)
    common = Lesson(0, t1, t2, "Математика")
    g1 = Lesson(1, t1, t2, "Англійська мова (1 група)")
    g2 = Lesson(1, t1, t2, "Англійська мова (2 група)")
    boys = Lesson(2, t1, t2, "Технології (хлопці)")
    girls = Lesson(2, t1, t2, "Технології (дівчата)")
    lessons = [common, g1, g2, boys, girls]
    assert (g1.group, g2.group, common.group, boys.sex, girls.sex) == (
        "1",
        "2",
        None,
        "boys",
        "girls",
    )
    assert select(lessons) == lessons
    assert select(lessons, group="2") == [common, g2, boys, girls]
    assert select(lessons, sex="girls") == [common, g1, g2, girls]
    assert select(lessons, group="1", sex="boys") == [common, g1, boys]


def test_lessons_json_round_trip_and_validation():
    from osvitni.timetable.parse import lessons_from_rows, lessons_to_rows

    lessons = parse_timetable("Понеділок, 08:30, 09:15, Математика(п)")
    assert lessons_from_rows(lessons_to_rows(lessons)) == lessons
    for bad in ([], "x", [[9, "08:30", "09:15", "М", None]], [[0, "09:15", "08:30", "М", None]],
                [[0, "08:30", "09:15", "М", "weekly"]]):  # fmt: skip
        with pytest.raises(TimetableError):
            lessons_from_rows(bad)


def test_template_has_instructions_and_boys_girls_example():
    import io

    from openpyxl import load_workbook

    from osvitni.timetable.xlsx import parse_xlsx, template_bytes

    data = template_bytes()
    ws = load_workbook(io.BytesIO(data)).worksheets[0]
    notes = " ".join(str(c.value) for c in ws["H"] if c.value)
    assert "Як заповнити" in notes and "(хл)" in notes and "(п)" in notes
    assert "Математика (п) / Інформатика (н)" in notes
    cells = [c.value for row in ws.iter_rows(max_col=6) for c in row if c.value]
    marked = [v for v in cells if "(п)" in v or "(н)" in v or "(хл)" in v]
    assert marked and all("/" in v for v in marked if v.count("(") > 1)
    sexes = {lesson.sex for lesson in parse_xlsx(data)}
    assert {"boys", "girls"} <= sexes


def test_merge_parts_sums_groups_into_one_subject():
    from osvitni.timetable.model import Lesson, merge_parts

    t1, t2, t3 = time(8, 30), time(9, 15), time(10, 10)
    lessons = [
        Lesson(0, t1, t2, "Англійська мова (1 група)"),
        Lesson(0, t1, t2, "Англійська мова (2 група)"),  # parallel: one lesson of the class
        Lesson(1, t2, t3, "Англійська мова (2 група)"),  # different time: adds up
        Lesson(2, t1, t2, "Технології (хлопці)", "even"),
        Lesson(2, t1, t2, "Технології (дівчата)", "even"),
    ]
    assert merge_parts(lessons) == [
        Lesson(0, t1, t2, "Англійська мова"),
        Lesson(1, t2, t3, "Англійська мова"),
        Lesson(2, t1, t2, "Технології", "even"),
    ]
    only_sexes = merge_parts(lessons, groups=False)
    assert {x.subject for x in only_sexes} == {
        "Англійська мова (1 група)",
        "Англійська мова (2 група)",
        "Технології",
    }


def test_slash_separated_marks():
    from osvitni.timetable.parse import split_cell

    assert split_cell("Математика (п) / Інформатика (н)") == [
        ("Математика", "even"),
        ("Інформатика", "odd"),
    ]
    assert split_cell("Технології (хл) / Технології (дв)") == [
        ("Технології (хлопці)", None),
        ("Технології (дівчата)", None),
    ]


@pytest.mark.parametrize(
    "text",
    [
        'Час,Пн,Вт\n08:30-09:15,"Мова, література",Хімія',
        "Час;Пн;Вт\n08:30-09:15;Мова, література;Хімія",
        'sep=;\nЧас;Пн;Вт\n08:30-09:15;"Мова, література";Хімія',
        'Пн, 08:30, 09:15, "Мова, література"\nВт, 08:30, 09:15, Хімія',
        "Пн, 08:30, 09:15, Мова, література\nВт; 08:30; 09:15; Хімія",
    ],
)
def test_a_comma_in_a_name_does_not_move_lessons(text):
    assert [(x.weekday, x.subject) for x in parse_timetable(text)] == [
        (0, "Мова, література"),
        (1, "Хімія"),
    ]


def test_a_line_break_in_a_quoted_cell_separates_groups():
    lessons = parse_timetable('Час;Пн;Вт\n08:30-09:15;"Хімія\nФізика";Мова')
    assert [x.subject for x in lessons] == ["Хімія", "Фізика", "Мова"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Час,Пн,Вт\n08:30-09:15,Мова, література,Хімія", "Рядок 2: клітинок більше"),
        ('Час;Пн;Вт\n08:30-09:15;"Мова;Хімія', "лапки"),
    ],
)
def test_ambiguous_csv_is_rejected(text, message):
    with pytest.raises(TimetableError, match=message):
        parse_timetable(text)
