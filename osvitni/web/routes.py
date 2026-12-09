"""Web entry points: the form page and the loss report."""

from datetime import date, datetime

from flask import Blueprint, Response, render_template, request

from ..alerts import repo as alerts_repo
from ..db import get_db
from ..errors import ValidationError
from ..losses import service as losses_service
from ..losses.overlap import KYIV
from ..timetable.model import WEEKDAY_NAMES
from ..timetable.parse import TimetableError, parse_timetable
from ..timetable.xlsx import parse_xlsx, template_bytes

bp = Blueprint("web", __name__, template_folder="templates", static_folder="static")

MAX_TIMETABLE_BYTES = 200_000
WHOLE_TERRITORY = "__whole__"  # form value for regions without raions (e.g. м. Київ)
SCHOOL_YEAR_START = date(2026, 9, 1)

EXAMPLE_TIMETABLE = """день, початок, кінець, предмет
Понеділок, 08:30, 09:15, Математика
Понеділок, 09:25, 10:10, Українська мова
Понеділок, 10:25, 11:10, Історія України
Вівторок, 08:30, 09:15, Англійська мова
Вівторок, 09:25, 10:10, Математика
Вівторок, 10:25, 11:10, Фізика
Середа, 08:30, 09:15, Українська література
Середа, 09:25, 10:10, Біологія
Середа, 10:25, 11:10, Математика
Четвер, 08:30, 09:15, Хімія
Четвер, 09:25, 10:10, Англійська мова
Четвер, 10:25, 11:10, Географія
Пʼятниця, 08:30, 09:15, Фізика
Пʼятниця, 09:25, 10:10, Інформатика
Пʼятниця, 10:25, 11:10, Фізкультура"""


def _fmt_utc_date(value: str | None) -> str:
    return value[8:10] + "." + value[5:7] + "." + value[0:4] if value else ""


def _today() -> date:
    return datetime.now(KYIV).date()


def _form_context(form: dict | None = None, error: str | None = None) -> dict:
    regions = alerts_repo.list_regions(get_db())
    by_oblast: dict[str, list[str]] = {}
    for r in regions:
        by_oblast.setdefault(r.oblast, []).append(r.raion)
    form = form or {}
    first, last, total = alerts_repo.data_range(get_db())
    data_info = {
        "total": total,
        "first": _fmt_utc_date(first),
        "last": _fmt_utc_date(last),
    }
    return {
        "data_info": data_info,
        "regions": by_oblast,
        "form": {
            "oblast": form.get("oblast", ""),
            "raion": form.get("raion", ""),
            "date_from": form.get("date_from", SCHOOL_YEAR_START.isoformat()),
            "date_to": form.get("date_to", _today().isoformat()),
            "timetable": form.get("timetable", ""),
        },
        "example": EXAMPLE_TIMETABLE,
        "error": error,
    }


@bp.get("/")
def index():
    return render_template("index.html", **_form_context())


def _parse_date(value: str, label: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(f"Некоректна дата: {label}.") from exc


@bp.post("/report")
def report():
    form = request.form.to_dict()
    upload = request.files.get("timetable_file")
    try:
        oblast, raion = form.get("oblast", ""), form.get("raion", "")
        if raion == WHOLE_TERRITORY:
            raion = ""
        regions = _form_context()["regions"]
        if raion not in regions.get(oblast, []):
            raise ValidationError("Оберіть область і район зі списку.")
        first = _parse_date(form.get("date_from", ""), "початок періоду")
        last = _parse_date(form.get("date_to", ""), "кінець періоду")
        if last < first:
            raise ValidationError("Кінець періоду раніше за початок.")
        if (last - first).days > 400:
            raise ValidationError("Період не може бути довшим за рік.")
        lessons = _lessons_from(upload, form)
    except (ValidationError, TimetableError) as exc:
        return _form_error(form, str(exc))

    view = losses_service.build_report(
        get_db(), oblast, raion, lessons, first, last, datetime.now(KYIV)
    )
    return render_template(
        "report.html",
        oblast=oblast,
        raion=raion,
        first=first,
        last=last,
        view=view,
        report=view.report,
        source_name=upload.filename if upload and upload.filename else None,
        chart_data=_chart_data(view),
        weekdays=WEEKDAY_NAMES,
    )


def _lessons_from(upload, form: dict):
    if not (upload and upload.filename):
        if not form.get("timetable", "").strip():
            raise ValidationError("Завантажте файл розкладу або вставте його текстом.")
        return parse_timetable(form["timetable"])
    raw = upload.read(MAX_TIMETABLE_BYTES + 1)
    if len(raw) > MAX_TIMETABLE_BYTES:
        raise ValidationError("Файл розкладу завеликий (максимум 200 КБ).")
    name = upload.filename.lower()
    if name.endswith(".xlsx"):
        return parse_xlsx(raw)
    if name.endswith(".xls"):
        raise ValidationError("Старий формат .xls не підтримується — збережіть файл як .xlsx.")
    try:
        return parse_timetable(raw.decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise ValidationError("Файл має бути Excel (.xlsx) або CSV у кодуванні UTF-8.") from exc


def _round(values, digits=1):
    return [round(v, digits) for v in values]


def _chart_data(view) -> dict:
    """Everything the report page's charts need, as plain JSON."""
    r = view.report

    def buckets(items):
        return {
            "labels": [b.label for b in items],
            "lostHours": _round([b.lost_minutes / 60 for b in items], 2),
            "percent": _round([b.percent for b in items]),
            "alerts": [b.alerts for b in items],
            "incomplete": [b.incomplete for b in items],
        }

    top = sorted(r.subjects, key=lambda s: s.percent, reverse=True)[:5]
    return {
        "top": {
            "labels": [s.subject for s in top],
            "percent": _round([s.percent for s in top]),
            "lostHours": _round([s.lost_minutes / 60 for s in top], 2),
        },
        "weeks": buckets(view.weeks),
        "months": buckets(view.months),
        "subjectMonths": {
            "labels": [b.label for b in view.months],
            "incomplete": [b.incomplete for b in view.months],
            "series": {k: _round([m / 60 for m in v], 2) for k, v in view.subject_months.items()},
        },
    }


@bp.get("/template.xlsx")
def timetable_template():
    return Response(
        template_bytes(),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=rozklad-shablon.xlsx"},
    )


def _form_error(form: dict, message: str):
    return render_template("index.html", **_form_context(form, message)), 400
