import sqlite3

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from database.db import get_db
from security import current_user, roles_required


patients_bp = Blueprint("patients", __name__, url_prefix="/patients")
STAFF = ("admin", "receptionist", "doctor")


def _patient_for_user(user):
    return get_db().execute("SELECT * FROM patients WHERE user_id = ?", (user["id"],)).fetchone()


@patients_bp.get("/")
@roles_required(*STAFF, "patient")
def index():
    user = current_user()
    query = request.args.get("q", "").strip()
    if user["role"] == "patient":
        rows = [_patient_for_user(user)] if _patient_for_user(user) else []
    else:
        rows = get_db().execute(
            """SELECT * FROM patients WHERE full_name LIKE ? OR phone LIKE ?
               OR CAST(id AS TEXT) = ? ORDER BY full_name LIMIT 100""",
            ("%" + query[:80] + "%", "%" + query[:80] + "%", query),
        ).fetchall()
    return render_template("patients/index.html", patients=rows, query=query)


@patients_bp.route("/new", methods=("GET", "POST"))
@roles_required("admin", "receptionist")
def create():
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        try:
            age_text = request.form.get("age", "").strip()
            age = int(age_text) if age_text else None
            if not name or (age is not None and not 0 <= age <= 150):
                raise ValueError
        except ValueError:
            flash("Enter a patient name and a valid age (0-150).", "error")
            return render_template("patients/form.html", patient=None)
        try:
            cursor = get_db().execute(
                """INSERT INTO patients
                   (full_name, age, gender, phone, blood_group, emergency_contact,
                    chronic_conditions, allergies, date_of_birth)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (name, age, request.form.get("gender", "").strip(), phone,
                 request.form.get("blood_group", "").strip(),
                 request.form.get("emergency_contact", "").strip(),
                 request.form.get("chronic_conditions", "").strip(),
                 request.form.get("allergies", "").strip(),
                 request.form.get("date_of_birth", "").strip() or None),
            )
            get_db().commit()
            flash("Patient record created.", "success")
            return redirect(url_for("patients.detail", patient_id=cursor.lastrowid))
        except sqlite3.IntegrityError:
            flash("Could not save this patient record.", "error")
    return render_template("patients/form.html", patient=None)


@patients_bp.get("/<int:patient_id>")
@roles_required(*STAFF, "patient")
def detail(patient_id):
    patient = get_db().execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if not patient:
        abort(404)
    user = current_user()
    if user["role"] == "patient" and patient["user_id"] != user["id"]:
        abort(403)
    visits = get_db().execute(
        """SELECT e.*, a.id AS appointment_id, a.appointment_date, a.appointment_time,
                  a.token_number, duser.full_name AS doctor_name
           FROM encounters e JOIN appointments a ON a.id = e.appointment_id
           JOIN doctors d ON d.id = a.doctor_id JOIN users duser ON duser.id = d.user_id
           WHERE a.patient_id = ? ORDER BY a.appointment_date DESC""",
        (patient_id,),
    ).fetchall()
    appointments = get_db().execute(
        """SELECT a.*, u.full_name AS doctor_name FROM appointments a
           JOIN doctors d ON d.id = a.doctor_id JOIN users u ON u.id = d.user_id
           WHERE a.patient_id = ? ORDER BY a.appointment_date DESC, a.appointment_time DESC""",
        (patient_id,),
    ).fetchall()
    return render_template("patients/detail.html", patient=patient, visits=visits, appointments=appointments)


@patients_bp.route("/<int:patient_id>/edit", methods=("GET", "POST"))
@roles_required("admin", "receptionist", "patient")
def edit(patient_id):
    patient = get_db().execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if not patient:
        abort(404)
    user = current_user()
    if user["role"] == "patient" and patient["user_id"] != user["id"]:
        abort(403)
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        try:
            age_text = request.form.get("age", "").strip()
            age = int(age_text) if age_text else None
            if not name or (age is not None and not 0 <= age <= 150):
                raise ValueError
        except ValueError:
            flash("Enter a patient name and valid age (0-150).", "error")
            return render_template("patients/form.html", patient=patient)
        get_db().execute(
            """UPDATE patients SET full_name = ?, age = ?, gender = ?, phone = ?,
               blood_group = ?, emergency_contact = ?, chronic_conditions = ?,
               allergies = ?, date_of_birth = ? WHERE id = ?""",
            (name, age, request.form.get("gender", "").strip(), phone,
             request.form.get("blood_group", "").strip(),
             request.form.get("emergency_contact", "").strip(),
             request.form.get("chronic_conditions", "").strip(),
             request.form.get("allergies", "").strip(),
             request.form.get("date_of_birth", "").strip() or None, patient_id),
        )
        get_db().commit()
        flash("Patient record updated.", "success")
        return redirect(url_for("patients.detail", patient_id=patient_id))
    return render_template("patients/form.html", patient=patient)
