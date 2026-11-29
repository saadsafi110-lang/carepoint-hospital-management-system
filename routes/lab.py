import sqlite3
import uuid
from pathlib import Path

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from werkzeug.utils import secure_filename

from database.db import get_db
from security import current_user, roles_required


lab_bp = Blueprint("lab", __name__, url_prefix="/lab")
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "txt"}
MIME_TYPES = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "txt": "text/plain",
}


@lab_bp.get("/")
@roles_required("admin", "doctor", "lab_tech", "patient")
def index():
    db = get_db()
    user = current_user()
    query = """SELECT o.*, p.full_name AS patient_name, e.appointment_id,
                      r.id AS report_id, r.original_name
               FROM lab_orders o JOIN patients p ON p.id = o.patient_id
               JOIN encounters e ON e.id = o.encounter_id
               LEFT JOIN lab_reports r ON r.order_id = o.id"""
    params = []
    if user["role"] == "patient":
        query += " WHERE p.user_id = ?"
        params.append(user["id"])
    elif user["role"] == "doctor":
        query += """ WHERE e.appointment_id IN
                     (SELECT id FROM appointments WHERE doctor_id =
                      (SELECT id FROM doctors WHERE user_id = ?))"""
        params.append(user["id"])
    query += " ORDER BY o.created_at DESC LIMIT 200"
    orders = db.execute(query, params).fetchall()
    return render_template("lab/index.html", orders=orders)


@lab_bp.post("/<int:order_id>/status")
@roles_required("admin", "lab_tech")
def update_status(order_id):
    status = request.form.get("status", "")
    if status not in ("ordered", "in_progress", "completed", "cancelled"):
        abort(400, description="Invalid laboratory order status.")
    cursor = get_db().execute("UPDATE lab_orders SET status = ? WHERE id = ?", (status, order_id))
    get_db().commit()
    if not cursor.rowcount:
        abort(404)
    flash("Laboratory order updated.", "success")
    return redirect(url_for("lab.index"))


@lab_bp.post("/<int:order_id>/upload")
@roles_required("admin", "lab_tech")
def upload_report(order_id):
    db = get_db()
    if not db.execute("SELECT id FROM lab_orders WHERE id = ?", (order_id,)).fetchone():
        abort(404)
    uploaded = request.files.get("report")
    if not uploaded or not uploaded.filename:
        flash("Choose a report file to upload.", "error")
        return redirect(url_for("lab.index"))
    safe_name = secure_filename(uploaded.filename)
    extension = Path(safe_name).suffix.lower().lstrip(".")
    if not safe_name or extension not in ALLOWED_EXTENSIONS:
        flash("Allowed report formats: PDF, PNG, JPG, JPEG, and TXT.", "error")
        return redirect(url_for("lab.index"))

    stored_name = "{}.{}".format(uuid.uuid4().hex, extension)
    upload_folder = Path(current_app.config["UPLOAD_FOLDER"])
    target = upload_folder / stored_name
    uploaded.save(str(target))
    try:
        db.execute(
            """INSERT INTO lab_reports
               (order_id, stored_name, original_name, content_type, uploaded_by)
               VALUES (?, ?, ?, ?, ?)""",
            (order_id, stored_name, safe_name, MIME_TYPES[extension], current_user()["id"]),
        )
        db.execute("UPDATE lab_orders SET status = 'completed' WHERE id = ?", (order_id,))
        db.commit()
    except sqlite3.Error:
        db.rollback()
        if target.exists():
            target.unlink()
        raise
    flash("Report uploaded.", "success")
    return redirect(url_for("lab.index"))


@lab_bp.get("/reports/<int:report_id>")
@roles_required("admin", "doctor", "lab_tech", "patient")
def download_report(report_id):
    report = get_db().execute(
        """SELECT r.*, p.user_id AS patient_user_id, e.appointment_id, d.user_id AS doctor_user_id
           FROM lab_reports r JOIN lab_orders o ON o.id = r.order_id
           JOIN patients p ON p.id = o.patient_id JOIN encounters e ON e.id = o.encounter_id
           JOIN appointments a ON a.id = e.appointment_id
           JOIN doctors d ON d.id = a.doctor_id WHERE r.id = ?""",
        (report_id,),
    ).fetchone()
    if not report:
        abort(404)
    user = current_user()
    if user["role"] == "patient" and report["patient_user_id"] != user["id"]:
        abort(403)
    if user["role"] == "doctor" and report["doctor_user_id"] != user["id"]:
        abort(403)
    return send_from_directory(
        current_app.config["UPLOAD_FOLDER"], report["stored_name"],
        as_attachment=True, download_name=report["original_name"],
        mimetype=report["content_type"]
    )
