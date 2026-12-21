"""Web entry points: the form page and the loss report."""

import json
import re
from datetime import date, datetime

from flask import Blueprint, Response, render_template, request

from ..alerts import repo as alerts_repo
from ..config import SCHOOL_YEAR_START
from ..db import get_db
from ..errors import ValidationError
from ..losses import service as losses_service
from ..losses.overlap import KYIV
from ..timetable.model import (
    PARITY_LABELS,
    SEX_LABELS,
    WEEKDAY_NAMES,
    base_subject,
    merge_parts,
    select,
)
from ..timetable.parse import (
    TimetableError,
    lessons_from_rows,
    lessons_to_rows,
    parse_timetable,
)
from ..timetable.xlsx import parse_xlsx, template_bytes

bp = Blueprint("web", __name__, template_folder="templates", static_folder="static")

MAX_TIMETABLE_BYTES = 200_000
WHOLE_TERRITORY = "__whole__"  # form value for regions without raions (e.g. м. Київ)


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
        "school_year_start": SCHOOL_YEAR_START.strftime("%d.%m.%Y"),
        "regions": by_oblast,
        "form": {"oblast": form.get("oblast", ""), "raion": form.get("raion", "")},
        "error": error,
    }


@bp.get("/")
def dashboard():
    """The whole school: the page itself; its numbers come from /api."""
    return render_template("dashboard.html")


@bp.get("/upload")
def index():
    """A report for one class from the visitor's own file."""
    return render_template("index.html", **_form_context())


ALL = "all"  # report filter value: the whole class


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
        if form.get("lessons") and not (upload and upload.filename):
            lessons = _lessons_from_json(form["lessons"])  # the report page re-requesting itself
            source_name = form.get("source_name") or None
        else:
            lessons = _lessons_from(upload)
            source_name = upload.filename
    except (ValidationError, TimetableError) as exc:
        return _form_error(form, str(exc))

    # Which part of the class to show: group 1 / 2 and boys / girls, or everyone.
    groups = sorted({x.group for x in lessons if x.group}, key=int)
    sexes = [s for s in SEX_LABELS if any(x.sex == s for x in lessons)]
    group = form.get("group") if form.get("group") in groups else ALL
    sex = form.get("sex") if form.get("sex") in sexes else ALL
    chosen = select(lessons, None if group == ALL else group, None if sex == ALL else sex)
    # "Разом": the parts of the class are summed into one subject (e.g. one "Англійська мова").
    chosen = merge_parts(chosen, groups=group == ALL, sexes=sex == ALL)

    # The analysis period is always the current school year so far.
    first, last = SCHOOL_YEAR_START, _today()
    view = losses_service.build_report(
        get_db(), oblast, raion, chosen, first, last, datetime.now(KYIV)
    )
    return render_template(
        "report.html",
        oblast=oblast,
        raion=raion,
        raion_value=form.get("raion", ""),
        first=first,
        last=last,
        view=view,
        report=view.report,
        source_name=source_name,
        lessons_json=json.dumps(lessons_to_rows(lessons), ensure_ascii=False),
        filters={
            "groups": groups,
            "sexes": [(s, SEX_LABELS[s]) for s in sexes],
            "group": group,
            "sex": sex,
        },
        chart_data=_chart_data(view),
        state=_view_state(form, view.report.subjects),
        weekdays=WEEKDAY_NAMES,
        parity_labels=PARITY_LABELS,
    )


TABS = ("tab-overview", "tab-subjects", "tab-period")
# The "За періодом" range picker: mode plus up to two ISO dates, e.g. "range|2026-11-02|2026-11-20".
PERIOD_STATE = re.compile(r"(last5|day|week|range|year)(\|\d{4}-\d{2}-\d{2}){0,2}")


def _view_state(form: dict, subjects) -> dict:
    """Which tab / subject / week-or-month the page opens with, so that after a filter change the
    user stays where they were (rendered by the server: no flash of the first tab)."""
    tab = form.get("view_tab") if form.get("view_tab") in TABS else TABS[0]
    unit = "months" if form.get("view_unit") == "months" else "weeks"
    by_pct = sorted(subjects, key=lambda x: x.percent, reverse=True)
    wanted = form.get("view_subject", "")
    names = [x.subject for x in by_pct]
    subject = next((n for n in names if n == wanted), None) or next(
        (n for n in names if wanted and base_subject(n) == base_subject(wanted)), None
    )
    period = form.get("view_period", "")
    if not PERIOD_STATE.fullmatch(period):
        period = ""
    return {
        "tab": tab,
        "unit": unit,
        "subject": subject or (names[0] if names else None),
        "period": period,
    }


def _lessons_from_json(text: str):
    if len(text) > MAX_TIMETABLE_BYTES:
        raise ValidationError("Розклад завеликий — завантажте файл ще раз.")
    try:
        rows = json.loads(text)
    except ValueError as exc:
        raise ValidationError("Не вдалося прочитати розклад — завантажте файл ще раз.") from exc
    return lessons_from_rows(rows)


def _lessons_from(upload):
    if not (upload and upload.filename):
        raise ValidationError("Завантажте файл розкладу (Excel або CSV).")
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

    lessons_by_day: dict[str, list] = {}
    for o in sorted(r.occurrences, key=lambda o: (o.day, o.start, o.subject)):
        lessons_by_day.setdefault(o.day.isoformat(), []).append(
            [o.start, o.subject, o.scheduled_minutes, round(o.lost_minutes, 1)]
        )
    top = sorted(r.subjects, key=lambda s: s.percent, reverse=True)[:5]
    return {
        "top": {
            "labels": [s.subject for s in top],
            "percent": _round([s.percent for s in top]),
            "lostHours": _round([s.lost_minutes / 60 for s in top], 2),
        },
        "daily": {
            # school days only (days with lessons), oldest first; minutes
            "days": [
                [d.day.isoformat(), d.scheduled_minutes, round(d.lost_minutes, 1)] for d in r.days
            ],  # fmt: skip
            "lessons": lessons_by_day,
            "gaps": [[a.isoformat(), b.isoformat()] for a, b in view.gaps],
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
