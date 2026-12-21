"""osvitni-vtraty — Flask app factory."""

from flask import Flask


def create_app(test_config: dict | None = None) -> Flask:
    from dotenv import load_dotenv

    from . import db, migrate
    from .alerts import cli as alerts_cli
    from .config import load_config
    from .errors import register_error_handlers
    from .timetable import cli as timetable_cli
    from .web.api import bp as api_bp
    from .web.routes import bp as web_bp

    load_dotenv()
    # Static files are served by the web blueprint (osvitni/web/static), not the app.
    app = Flask(__name__, instance_relative_config=True, static_folder=None)
    app.config.from_mapping(load_config(app.instance_path))
    if test_config:
        app.config.from_mapping(test_config)

    db.init_app(app)
    migrate.init_app(app)
    alerts_cli.init_app(app)
    timetable_cli.init_app(app)
    register_error_handlers(app)
    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp)
    return app
