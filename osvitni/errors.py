"""AppError hierarchy and error rendering (HTML pages in Ukrainian, JSON envelope for /api/*)."""

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException


class AppError(Exception):
    status = 500
    code = "internal_error"
    message = "Сталася внутрішня помилка."

    def __init__(self, message: str | None = None):
        super().__init__(message or self.message)
        self.message = message or self.message


class ValidationError(AppError):
    status = 400
    code = "validation_error"
    message = "Некоректні дані."


class NotFound(AppError):
    status = 404
    code = "not_found"
    message = "Сторінку не знайдено."


class UpstreamError(AppError):
    status = 502
    code = "upstream_error"
    message = "Зовнішнє джерело даних недоступне."


def _render(status: int, code: str, message: str):
    if request.path.startswith("/api/"):
        return jsonify({"error": {"code": code, "message": message}}), status
    return render_template("error.html", status=status, message=message), status


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(AppError)
    def handle_app_error(err: AppError):
        return _render(err.status, err.code, err.message)

    @app.errorhandler(HTTPException)
    def handle_http(err: HTTPException):
        if err.code == 404:
            return _render(404, NotFound.code, NotFound.message)
        return _render(err.code or 500, "http_error", err.name)

    @app.errorhandler(Exception)
    def handle_unexpected(err: Exception):
        app.logger.exception("Unhandled error")  # traceback to server log only, never to client
        return _render(AppError.status, AppError.code, AppError.message)
