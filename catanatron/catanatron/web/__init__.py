import os

from flask import Flask
from flask_cors import CORS


def _create_tables(db, attempts=3):
    """create_all, tolerating other workers doing the same at the same time.

    Several gunicorn workers start together; when a table is new, two of them
    can both try to create it and the loser gets a duplicate-object error.
    By then the table exists, so trying again succeeds.
    """
    import time

    from sqlalchemy.exc import IntegrityError, ProgrammingError

    for attempt in range(attempts):
        try:
            db.create_all()
            return
        except (IntegrityError, ProgrammingError):
            db.session.rollback()
            if attempt == attempts - 1:
                raise
            time.sleep(0.5 * (attempt + 1))


def create_app(test_config=None):
    """Create and configure an instance of the Flask application."""
    app = Flask(__name__)
    CORS(app)

    # ===== Load base configuration
    database_url = os.environ.get("DATABASE_URL", "sqlite:///:memory:")
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    secret_key = os.environ.get("SECRET_KEY", "dev")
    app.config.from_mapping(
        SECRET_KEY=secret_key,
        SQLALCHEMY_DATABASE_URI=database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    if test_config is not None:
        app.config.update(test_config)

    # ===== Initialize Database
    from catanatron.web.models import db

    with app.app_context():
        db.init_app(app)
        _create_tables(db)

    # ===== Initialize Routes
    from . import api

    app.register_blueprint(api.bp)

    return app
