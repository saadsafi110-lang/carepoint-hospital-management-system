from flask import Blueprint, render_template, request

from database.db import get_db
from security import current_user, roles_required


dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


@dashboard_bp.get("/")
@roles_required("admin", "receptionist", "doctor", "lab_tech", "patient")
def index():
    db = get_db()
    user = current_user()
    today = db.execute("SELECT date('now', 'localtime') AS day").fetchone()["day"]
    stats = {
        "patients": db.execute("SELECT COUNT(*) AS n FROM patients").fetchone()["n"],
        "doctors": db.execute("SELECT COUNT(*) AS n FROM doctors").fetchone()["n"],
        "appointments": db.execute(
            "SELECT COUNT(*) AS n FROM appointments WHERE appointment_date = ?", (today,)
        ).fetchone()["n"],
        "pending_labs": db.execute(
            "SELECT COUNT(*) AS n FROM lab_orders WHERE status IN ('ordered', 'in_progress')"
        ).fetchone()["n"],
        "unpaid_invoices": db.execute(
            "SELECT COUNT(*) AS n FROM invoices WHERE status != 'paid'"
        ).fetchone()["n"],
    }

    query = request.args.get("q", "").strip()
    results = []
    if query and user["role"] in ("admin", "receptionist", "doctor", "lab_tech"):
        pattern = "%" + query[:80] + "%"
        results = db.execute(
            """SELECT a.id AS appointment_id, a.token_number, a.appointment_date,
                      a.appointment_time, a.status, p.id AS patient_id, p.full_name,
                      p.phone, d.id AS doctor_id, u.full_name AS doctor_name
               FROM appointments a
               JOIN patients p ON p.id = a.patient_id
               JOIN doctors d ON d.id = a.doctor_id
               JOIN users u ON u.id = d.user_id
               WHERE p.full_name LIKE ? OR p.phone LIKE ? OR CAST(a.token_number AS TEXT) LIKE ?
                  OR CAST(a.id AS TEXT) = ? OR CAST(p.id AS TEXT) = ?
               ORDER BY a.appointment_date DESC, a.appointment_time DESC LIMIT 50""",
            (pattern, pattern, pattern, query, query),
        ).fetchall()
    elif query and user["role"] == "patient":
        results = db.execute(
            """SELECT a.id AS appointment_id, a.token_number, a.appointment_date,
                      a.appointment_time, a.status, p.id AS patient_id, p.full_name,
                      p.phone, d.id AS doctor_id, u.full_name AS doctor_name
               FROM appointments a
               JOIN patients p ON p.id = a.patient_id
               JOIN doctors d ON d.id = a.doctor_id
               JOIN users u ON u.id = d.user_id
               WHERE p.user_id = ? AND (CAST(a.token_number AS TEXT) LIKE ?
                  OR CAST(a.id AS TEXT) = ?)
               ORDER BY a.appointment_date DESC LIMIT 50""",
            (user["id"], "%" + query[:80] + "%", query),
        ).fetchall()

    appointments = db.execute(
        """SELECT a.id, a.token_number, a.appointment_date, a.appointment_time, a.status,
                  p.full_name AS patient_name, u.full_name AS doctor_name
           FROM appointments a JOIN patients p ON p.id = a.patient_id
           JOIN doctors d ON d.id = a.doctor_id JOIN users u ON u.id = d.user_id
           WHERE a.appointment_date = ? AND a.status != 'cancelled'
           ORDER BY a.appointment_time LIMIT 10""",
        (today,),
    ).fetchall()
    if user["role"] == "patient":
        patient = db.execute("SELECT id FROM patients WHERE user_id = ?", (user["id"],)).fetchone()
        appointments = db.execute(
            """SELECT a.id, a.token_number, a.appointment_date, a.appointment_time, a.status,
                      p.full_name AS patient_name, u.full_name AS doctor_name
               FROM appointments a JOIN patients p ON p.id = a.patient_id
               JOIN doctors d ON d.id = a.doctor_id JOIN users u ON u.id = d.user_id
               WHERE p.user_id = ? AND a.appointment_date >= ?
               ORDER BY a.appointment_date, a.appointment_time LIMIT 10""",
            (user["id"], today),
        ).fetchall() if patient else []

    return render_template(
        "dashboard/index.html", stats=stats, appointments=appointments,
        results=results, query=query, today=today
    )
