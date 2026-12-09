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
TEMPLATE_ROWS = [
    ("08:30–09:15", "Математика", "Українська мова", "Математика", EN_GROUPS, "Фізика"),
    ("09:25–10:10", "Українська мова", "Математика(п) Інформатика(н)", "Фізика",
     "Історія України", "Математика"),
    ("10:25–11:10", EN_GROUPS, "Біологія", "Хімія", "Математика", "Українська література"),
    ("11:30–12:15", "Історія України", "Фізкультура", "Українська література", "Географія",
     "Інформатика(п) Мистецтво(н)"),
    ("12:25–13:10", "Фізкультура", "Географія", "Біологія(н)", "Фізкультура", ""),
]  # fmt: skip

HELP_LINES = [
    "Як заповнити розклад",
    "",
    "• Перша колонка — час уроку: коли починається і коли закінчується, наприклад 08:30–09:15.",
    "• Далі — колонка на кожен день тижня; у клітинках — предмети: перший урок, під ним другий…",
    "• Порожня клітинка — уроку немає. Рядки й дні можна додавати або прибирати.",
    "",
    "Групи",
    "• Клас ділиться на групи? Запишіть обидві в одній клітинці через «/»:",
    f"  {EN_GROUPS}",
    "  Кожна група рахується як окремий предмет.",
    "",
    "Парні й непарні тижні",
    "• Якщо урок є не щотижня, додайте позначку: (н) — непарний тиждень, (п) — парний.",
    "  Наприклад: Математика(п) Інформатика(н) —",
    "  математика на парних тижнях, інформатика на непарних.",
    "• Навчальний рік починається з непарного тижня: тиждень 1 вересня — непарний.",
    "• Урок без позначки — щотижня.",
]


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
    for row in ws.iter_rows(min_row=2):
        row[0].font = Font(bold=True)
        row[0].fill = time_fill
        row[0].alignment = Alignment(horizontal="center", vertical="center")
        for cell in row[1:]:
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[row[0].row].height = 34
    ws.row_dimensions[1].height = 22
    ws.column_dimensions["A"].width = 14
    for col in "BCDEF":
        ws.column_dimensions[col].width = 26
    ws.freeze_panes = "B2"

    help_ws = wb.create_sheet("Як заповнити")
    for line in HELP_LINES:
        help_ws.append([line])
    for idx in (1, 7, 12):  # section titles
        help_ws.cell(row=idx, column=1).font = Font(bold=True)
    help_ws.column_dimensions["A"].width = 100

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
