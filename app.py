import os
import secrets
from pathlib import Path

from flask import Flask, abort, g, redirect, render_template, request, session, url_for

from database.db import close_db, get_db
from routes.admin import admin_bp
from routes.appointments import appointments_bp
from routes.auth import auth_bp
from routes.billing import billing_bp
from routes.consultations import consultations_bp
from routes.dashboard import dashboard_bp
from routes.directory import directory_bp
from routes.lab import lab_bp
from routes.patients import patients_bp
from security import current_user, csrf_token


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE_PATH=os.environ.get(
            "HMS_DATABASE", str(Path(__file__).parent / "database" / "hospital.db")
        ),
        UPLOAD_FOLDER=os.environ.get(
            "HMS_UPLOAD_FOLDER", str(Path(__file__).parent / "instance" / "reports")
        ),
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    app.teardown_appcontext(close_db)

    @app.before_request
    def protect_post_requests():
        if request.method == "POST":
            submitted = request.form.get("csrf_token", "")
            expected = session.get("_csrf_token", "")
            if not submitted or not expected or not secrets.compare_digest(submitted, expected):
                abort(400, description="Invalid or missing form security token. Refresh and retry.")

    @app.context_processor
    def inject_template_helpers():
        return {"current_user": current_user(), "csrf_token": csrf_token}

    @app.get("/")
    def index():
        if not current_user():
            return redirect(url_for("auth.login"))
        return redirect(url_for("dashboard.index"))

    for blueprint in (
        auth_bp,
        dashboard_bp,
        directory_bp,
        admin_bp,
        patients_bp,
        appointments_bp,
        consultations_bp,
        lab_bp,
        billing_bp,
    ):
        app.register_blueprint(blueprint)

    @app.errorhandler(413)
    def request_too_large(_error):
        return render_template("error.html", message="Upload exceeds the 10 MB limit."), 413

    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
