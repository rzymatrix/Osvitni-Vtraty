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


TEMPLATE_ROWS = [
    ("Понеділок", "08:30", "09:15", "Математика"),
    ("Понеділок", "09:25", "10:10", "Англійська мова (1 група)"),
    ("Понеділок", "09:25", "10:10", "Англійська мова (2 група)"),
    ("Понеділок", "10:25", "11:10", "Українська мова"),
    ("Вівторок", "08:30", "09:15", "Фізика"),
    ("Вівторок", "09:25", "10:10", "Історія України"),
    ("Вівторок", "10:25", "11:10", "Англійська мова (1 група)"),
    ("Вівторок", "10:25", "11:10", "Англійська мова (2 група)"),
]


def template_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Розклад"
    ws.append(["День", "Початок", "Кінець", "Предмет"])
    for row in TEMPLATE_ROWS:
        ws.append(list(row))
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="257DE0")
        cell.alignment = Alignment(horizontal="center")
    for col, width in zip("ABCD", (16, 12, 12, 32), strict=True):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"

    help_ws = wb.create_sheet("Як заповнити")
    for line in (
        ["Один урок — один рядок на аркуші «Розклад»."],
        ["День: Понеділок … Пʼятниця (або Пн, Вт, … чи 1–5)."],
        ["Час: у форматі 08:30."],
        ["Клас ділиться на групи? Додайте окремий рядок для кожної групи з тим самим часом,"],
        ["наприклад «Англійська мова (1 група)» і «Англійська мова (2 група)»."],
        ["Кожна група рахується як окремий предмет."],
        ["Можна завантажити й звичайну сітку: дні тижня в першому рядку,"],
        ["час уроку (08:30–09:15) у першій колонці, предмети в клітинках."],
        ["У сітці групи пишіть в одній клітинці через «/»."],
    ):
        help_ws.append(line)
    help_ws.column_dimensions["A"].width = 70

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
