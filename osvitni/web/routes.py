"""Web entry points: pages + small /api/* JSON endpoints feeding Chart.js."""

from flask import Blueprint, render_template

bp = Blueprint("web", __name__, template_folder="templates", static_folder="static")


@bp.get("/")
def index():
    return render_template("index.html")
