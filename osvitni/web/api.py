"""JSON for the dashboard: /api/meta, /api/my-report."""

from datetime import date, datetime

from flask import Blueprint, jsonify, request

from ..alerts.model import Region
from ..db import get_db
from ..errors import ValidationError
from ..losses import school_service
from ..losses.overlap import KYIV
from ..timetable.parse import TimetableError, lessons_from_rows
from ..timetable.school import classes_from_json

bp = Blueprint("api", __name__, url_prefix="/api")


def _today() -> date:
    return datetime.now(KYIV).date()


def _date(value) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValidationError("Вкажіть початок і кінець періоду.") from None


@bp.get("/meta")
def meta():
    return jsonify(school_service.meta(_today()))


def _names(data: dict, key: str) -> list[str] | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise ValidationError("Некоректний запит.")
    return value


@bp.post("/my-report")
def my_report():
    """{from, to, oblast, raion, settings?, subjects?} + one class: lessons, group?, sex?
    or a whole school: classes, only? (names of the chosen classes)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("Некоректний запит.")
    try:
        if data.get("classes"):
            own = classes_from_json(data["classes"])
        else:
            own = lessons_from_rows(data.get("lessons"))
    except TimetableError as err:
        raise ValidationError(str(err)) from None
    group, sex, oblast, raion = (
        str(data.get(key) or "") for key in ("group", "sex", "oblast", "raion")
    )
    return jsonify(
        school_service.own_report(
            get_db(),
            own,
            Region(oblast, raion),
            data.get("settings"),
            _date(data.get("from")),
            _date(data.get("to")),
            datetime.now(KYIV),
            class_names=_names(data, "only"),
            subjects=_names(data, "subjects"),
            group=group or None,
            sex=sex or None,
        )
    )
