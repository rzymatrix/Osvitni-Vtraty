"""Excel (.xlsx) timetable reading and the downloadable template. No Flask, no DB."""

import io
from datetime import datetime, time

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .model import Lesson
from .parse import Table, TimetableError, parse_table


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        value = value.time()
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, float) and 0 < value < 1:  # Excel time stored as a fraction of a day
        minutes = round(value * 24 * 60)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def read_rows(data: bytes) -> Table:
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several unrelated types for bad files
        raise TimetableError(
            "Не вдалося відкрити файл Excel. Збережіть його у форматі .xlsx."
        ) from exc
    try:
        ws = wb.worksheets[0]
        return [[_cell_text(v) for v in row] for row in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def parse_xlsx(data: bytes) -> list[Lesson]:
    return parse_table(read_rows(data))


TEMPLATE_DAYS = ["Понеділок", "Вівторок", "Середа", "Четвер", "Пʼятниця"]
EN_GROUPS = "Англійська мова (1 група) / Англійська мова (2 група)"
WORK_SPLIT = "Технології (хл) / Технології (дв)"
TEMPLATE_ROWS = [
    ("08:30–09:15", "Математика", "Українська мова", "Математика", EN_GROUPS, "Фізика"),
    ("09:25–10:10", "Українська мова", "Математика (п) / Інформатика (н)", "Фізика",
     "Історія України", "Математика"),
    ("10:25–11:10", EN_GROUPS, "Біологія", "Хімія", "Математика", "Українська література"),
    ("11:30–12:15", "Історія України", "Фізкультура", "Українська література", "Географія",
     "Інформатика (п) / Мистецтво (н)"),
    ("12:25–13:10", "Фізкультура", "Географія", "Біологія (н)", "Фізкультура", WORK_SPLIT),
    ("13:20–14:05", "Хімія", "Інформатика", "Географія", "Біологія", "Фізкультура"),
    ("14:15–15:00", "Мистецтво", "Хімія", "Основи здоровʼя", "Українська мова", ""),
    ("15:15–16:00", "", "Зарубіжна література", "", "Мистецтво", ""),
]  # fmt: skip

HELP_TITLE = "Як заповнити розклад"
HELP_SECTIONS = [
    ("Основне", [
        "1. Перша колонка — час уроку: початок і кінець, наприклад 08:30–09:15.",
        "2. Далі — колонка на кожен день тижня.",
        "    У клітинках — предмети: перший урок, під ним другий і так далі.",
        "3. Порожня клітинка — уроку немає.",
        "    Рядки (уроки) і колонки (наприклад, «Субота») можна додавати або прибирати.",
        "4. Приклади в таблиці замініть своїм розкладом.",
        "    Ця інструкція на розрахунок не впливає — її можна не видаляти.",
    ]),
    ("Кілька предметів в одній клітинці — через «/»", [
        "Групи, хлопці й дівчата, парні й непарні тижні — усе пишемо через «/».",
    ]),
    ("Клас ділиться на групи", [
        f"    {EN_GROUPS}",
        "У звіті можна дивитися втрати 1 групи, 2 групи або обох разом.",
    ]),
    ("Хлопці й дівчата окремо — позначки (хл) і (дв)", [
        f"    {WORK_SPLIT}",
        "У звіті можна дивитися втрати хлопців, дівчат або разом.",
    ]),
    ("Парні й непарні тижні — позначки (п) і (н)", [
        "    Математика (п) / Інформатика (н)",
        "Навчальний рік починається з непарного тижня: тиждень 1 вересня — непарний.",
        "Урок без позначки — щотижня. Позначки можна поєднувати:",
        "    Фізкультура (хл)(п) / Фізкультура (дв)(н)",
    ]),
    ("Збереження", [
        "Збережіть файл у форматі .xlsx і завантажте його на сайті.",
    ]),
]  # fmt: skip


def _help_lines() -> list[tuple[str, bool]]:
    """(text, is_heading) lines of the instructions; each short enough for one line."""
    lines: list[tuple[str, bool]] = [(HELP_TITLE, True)]
    for title, body in HELP_SECTIONS:
        lines += [("", False), (title, True)] + [(line, False) for line in body]
    return lines


HELP_COL = "H"  # instructions sit to the right of the timetable; the parser ignores them


def template_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Розклад"
    ws.append(["Час уроку", *TEMPLATE_DAYS])
    for row in TEMPLATE_ROWS:
        ws.append(list(row))

    head_fill = PatternFill("solid", fgColor="257DE0")
    time_fill = PatternFill("solid", fgColor="EEF5FE")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = head_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for row in ws.iter_rows(min_row=2, max_row=len(TEMPLATE_ROWS) + 1):
        row[0].font = Font(bold=True)
        row[0].fill = time_fill
        row[0].alignment = Alignment(horizontal="center", vertical="center")
        for cell in row[1:]:
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[row[0].row].height = 34
    ws.row_dimensions[1].height = 22
    ws.column_dimensions["A"].width = 14
    for col in "BCDEF":
        ws.column_dimensions[col].width = 31
    ws.column_dimensions["G"].width = 3
    ws.freeze_panes = "B2"

    # Instructions on the same sheet, to the right of the timetable: plain text, one line per
    # cell, no wrapping and no fill, so nothing gets clipped or looks painted over.
    ws.column_dimensions[HELP_COL].width = 95
    for idx, (text, heading) in enumerate(_help_lines(), start=1):
        cell = ws[f"{HELP_COL}{idx}"]
        cell.value = text or None
        cell.font = Font(bold=heading, size=13 if idx == 1 else 11,
                         color="1A5FB4" if heading else None)  # fmt: skip
        cell.alignment = Alignment(vertical="center")

    # ...and on its own sheet, for printing.
    help_ws = wb.create_sheet("Інструкція")
    for idx, (text, heading) in enumerate(_help_lines(), start=1):
        cell = help_ws.cell(row=idx, column=1, value=text or None)
        cell.font = Font(bold=heading, size=13 if idx == 1 else 11,
                         color="1A5FB4" if heading else None)  # fmt: skip
    help_ws.column_dimensions["A"].width = 95

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
