import sqlite3

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from database.db import get_db
from security import current_user, roles_required


consultations_bp = Blueprint("consultations", __name__, url_prefix="/consultations")


@consultations_bp.route("/<int:appointment_id>", methods=("GET", "POST"))
@roles_required("doctor", "admin", "patient")
def consult(appointment_id):
    db = get_db()
    user = current_user()
    appointment = db.execute(
        """SELECT a.*, p.id AS patient_id, p.user_id AS patient_user_id,
                  p.full_name AS patient_name,
                  p.chronic_conditions AS patient_conditions, p.allergies AS patient_allergies,
                  d.user_id AS doctor_user_id, u.full_name AS doctor_name
           FROM appointments a JOIN patients p ON p.id = a.patient_id
           JOIN doctors d ON d.id = a.doctor_id JOIN users u ON u.id = d.user_id
           WHERE a.id = ?""",
        (appointment_id,),
    ).fetchone()
    if not appointment:
        abort(404)
    if user["role"] == "doctor" and appointment["doctor_user_id"] != user["id"]:
        abort(403)
    if user["role"] == "patient" and appointment["patient_user_id"] != user["id"]:
        abort(403)
    if user["role"] == "patient" and request.method == "POST":
        abort(403)

    encounter = db.execute("SELECT * FROM encounters WHERE appointment_id = ?", (appointment_id,)).fetchone()
    prescriptions = []
    lab_orders = []
    if encounter:
        prescriptions = db.execute(
            "SELECT * FROM prescriptions WHERE encounter_id = ? ORDER BY id", (encounter["id"],)
        ).fetchall()
        lab_orders = db.execute(
            "SELECT * FROM lab_orders WHERE encounter_id = ? ORDER BY id DESC", (encounter["id"],)
        ).fetchall()

    if request.method == "POST":
        if encounter:
            abort(409, description="This appointment already has a consultation record.")
        complaint = request.form.get("chief_complaint", "").strip()
        diagnosis = request.form.get("diagnosis", "").strip()
        if not complaint or not diagnosis:
            flash("Chief complaint and diagnosis are required.", "error")
            return render_template(
                "consultations/consult.html", appointment=appointment,
                encounter=encounter, prescriptions=prescriptions, lab_orders=lab_orders
            )
        try:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                """INSERT INTO encounters
                   (appointment_id, chief_complaint, diagnosis, chronic_conditions, allergies, notes)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (appointment_id, complaint, diagnosis,
                 request.form.get("chronic_conditions", "").strip(),
                 request.form.get("allergies", "").strip(),
                 request.form.get("notes", "").strip()),
            )
            encounter_id = cursor.lastrowid
            medication = request.form.getlist("medication[]")
            dosage = request.form.getlist("dosage[]")
            instructions = request.form.getlist("instructions[]")
            for index, name in enumerate(medication):
                if name.strip():
                    db.execute(
                        """INSERT INTO prescriptions (encounter_id, medication, dosage, instructions)
                           VALUES (?, ?, ?, ?)""",
                        (encounter_id, name.strip(),
                         dosage[index].strip() if index < len(dosage) else "",
                         instructions[index].strip() if index < len(instructions) else ""),
                    )
            for test_name in request.form.getlist("lab_test[]"):
                if test_name.strip():
                    db.execute(
                        """INSERT INTO lab_orders (encounter_id, patient_id, test_name)
                           VALUES (?, ?, ?)""",
                        (encounter_id, appointment["patient_id"], test_name.strip()),
                    )
            db.execute(
                "UPDATE appointments SET status = 'completed' WHERE id = ?", (appointment_id,)
            )
            db.commit()
            flash("Consultation saved.", "success")
            return redirect(url_for("consultations.consult", appointment_id=appointment_id))
        except sqlite3.IntegrityError:
            db.rollback()
            flash("Consultation could not be saved because the record already exists.", "error")

    return render_template(
        "consultations/consult.html", appointment=appointment,
        encounter=encounter, prescriptions=prescriptions, lab_orders=lab_orders
    )
