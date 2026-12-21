"""JSON for the dashboard: /api/meta, /api/settings, /api/report."""

from datetime import date, datetime

from flask import Blueprint, jsonify, request

from ..db import get_db
from ..errors import ValidationError
from ..losses import school_service
from ..losses.overlap import KYIV

bp = Blueprint("api", __name__, url_prefix="/api")


def _today() -> date:
    return datetime.now(KYIV).date()


def _date_arg(name: str) -> date:
    try:
        return date.fromisoformat(request.args.get(name, ""))
    except ValueError:
        raise ValidationError("Вкажіть початок і кінець періоду.") from None


@bp.get("/meta")
def meta():
    return jsonify(school_service.meta(get_db(), _today()))


@bp.get("/settings")
def settings():
    return jsonify(school_service.get_settings(get_db()))


@bp.put("/settings")
def save_settings():
    data = request.get_json(silent=True)
    return jsonify(school_service.save_settings(get_db(), data, _today()))


@bp.get("/report")
def report():
    """?mode=school|class|subjects &from= &to= &class=5А&class=5Б &subject=Хімія ..."""
    return jsonify(
        school_service.report(
            get_db(),
            request.args.get("mode", "school"),
            _date_arg("from"),
            _date_arg("to"),
            request.args.getlist("class"),
            request.args.getlist("subject"),
            _today(),
        )
    )
