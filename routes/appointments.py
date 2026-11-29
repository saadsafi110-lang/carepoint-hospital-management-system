import sqlite3
from datetime import date, datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from database.db import get_db
from security import current_user, roles_required


appointments_bp = Blueprint("appointments", __name__, url_prefix="/appointments")


def _patient_id_for(user, selected):
    db = get_db()
    if user["role"] == "patient":
        row = db.execute("SELECT id FROM patients WHERE user_id = ?", (user["id"],)).fetchone()
        return row["id"] if row else None
    try:
        return int(selected)
    except (TypeError, ValueError):
        return None


@appointments_bp.get("/")
@roles_required("admin", "receptionist", "doctor", "patient")
def index():
    user = current_user()
    conditions, params = [], []
    if user["role"] == "patient":
        conditions.append("p.user_id = ?")
        params.append(user["id"])
    elif user["role"] == "doctor":
        conditions.append("d.user_id = ?")
        params.append(user["id"])
    query = "WHERE " + " AND ".join(conditions) if conditions else ""
    rows = get_db().execute(
        """SELECT a.*, p.full_name AS patient_name, u.full_name AS doctor_name,
                  dep.name AS department_name
           FROM appointments a JOIN patients p ON p.id = a.patient_id
           JOIN doctors d ON d.id = a.doctor_id JOIN users u ON u.id = d.user_id
           JOIN departments dep ON dep.id = d.department_id """
        + query + " ORDER BY a.appointment_date DESC, a.appointment_time DESC LIMIT 200",
        params,
    ).fetchall()
    return render_template("appointments/index.html", appointments=rows)


@appointments_bp.route("/new", methods=("GET", "POST"))
@roles_required("admin", "receptionist", "patient")
def create():
    db = get_db()
    user = current_user()
    patients = db.execute("SELECT id, full_name FROM patients ORDER BY full_name").fetchall()
    doctors = db.execute(
        """SELECT d.id, u.full_name, d.consultation_fee, d.specialization, dep.name AS department
           FROM doctors d JOIN users u ON u.id = d.user_id
           JOIN departments dep ON dep.id = d.department_id
           WHERE d.availability_status = 'available' AND dep.active = 1 ORDER BY u.full_name"""
    ).fetchall()
    if request.method == "POST":
        patient_id = _patient_id_for(user, request.form.get("patient_id"))
        try:
            doctor_id = int(request.form.get("doctor_id", ""))
            appointment_date = request.form.get("appointment_date", "")
            appointment_time = request.form.get("appointment_time", "")
            date.fromisoformat(appointment_date)
            time_value = datetime.strptime(appointment_time, "%H:%M").time()
            if date.fromisoformat(appointment_date) < date.today() or patient_id is None:
                raise ValueError
        except ValueError:
            flash("Select a valid patient, doctor, future date, and appointment time.", "error")
            return render_template("appointments/form.html", patients=patients, doctors=doctors, today=date.today().isoformat())

        schedule = db.execute(
            """SELECT start_time, end_time, slot_minutes FROM doctor_schedules
               WHERE doctor_id = ? AND weekday = ?""",
            (doctor_id, date.fromisoformat(appointment_date).weekday()),
        ).fetchall()
        matching = next(
            (s for s in schedule if s["start_time"] <= appointment_time < s["end_time"]
             and ((time_value.hour * 60 + time_value.minute)
                  - (int(s["start_time"][:2]) * 60 + int(s["start_time"][3:5]))) % s["slot_minutes"] == 0),
            None,
        )
        if not matching:
            flash("That time is outside the doctor's available schedule.", "error")
            return render_template("appointments/form.html", patients=patients, doctors=doctors, today=date.today().isoformat())

        try:
            db.execute("BEGIN IMMEDIATE")
            token = db.execute(
                """SELECT COALESCE(MAX(token_number), 0) + 1 AS next_token FROM appointments
                   WHERE doctor_id = ? AND appointment_date = ?""",
                (doctor_id, appointment_date),
            ).fetchone()["next_token"]
            cursor = db.execute(
                """INSERT INTO appointments
                   (patient_id, doctor_id, appointment_date, appointment_time,
                    token_number, reason, created_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (patient_id, doctor_id, appointment_date, appointment_time, token,
                 request.form.get("reason", "").strip(), user["id"]),
            )
            db.commit()
            flash("Appointment booked. Token number: {}.".format(token), "success")
            return redirect(url_for("appointments.detail", appointment_id=cursor.lastrowid))
        except sqlite3.IntegrityError:
            db.rollback()
            flash("That doctor and time slot is already booked.", "error")
    return render_template("appointments/form.html", patients=patients, doctors=doctors, today=date.today().isoformat())


@appointments_bp.get("/<int:appointment_id>")
@roles_required("admin", "receptionist", "doctor", "patient")
def detail(appointment_id):
    row = get_db().execute(
        """SELECT a.*, p.id AS patient_id, p.full_name AS patient_name, p.user_id AS patient_user_id,
                  d.user_id AS doctor_user_id, u.full_name AS doctor_name
           FROM appointments a JOIN patients p ON p.id = a.patient_id
           JOIN doctors d ON d.id = a.doctor_id JOIN users u ON u.id = d.user_id
           WHERE a.id = ?""",
        (appointment_id,),
    ).fetchone()
    if not row:
        abort(404)
    user = current_user()
    if user["role"] == "patient" and row["patient_user_id"] != user["id"]:
        abort(403)
    if user["role"] == "doctor" and row["doctor_user_id"] != user["id"]:
        abort(403)
    return render_template("appointments/detail.html", appointment=row)


@appointments_bp.post("/<int:appointment_id>/status")
@roles_required("admin", "receptionist", "doctor")
def update_status(appointment_id):
    status = request.form.get("status", "")
    allowed = ("checked_in", "in_consultation", "completed", "cancelled", "no_show")
    if status not in allowed:
        abort(400, description="Invalid appointment status.")
    db = get_db()
    user = current_user()
    condition = "id = ?"
    params = [status, appointment_id]
    if user["role"] == "doctor":
        condition += " AND doctor_id = (SELECT id FROM doctors WHERE user_id = ?)"
        params.append(user["id"])
    cursor = db.execute("UPDATE appointments SET status = ? WHERE " + condition, params)
    db.commit()
    if not cursor.rowcount:
        abort(404)
    flash("Appointment status updated.", "success")
    return redirect(url_for("appointments.detail", appointment_id=appointment_id))


@appointments_bp.route("/<int:appointment_id>/reschedule", methods=("GET", "POST"))
@roles_required("admin", "receptionist")
def reschedule(appointment_id):
    db = get_db()
    appointment = db.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,)).fetchone()
    if not appointment:
        abort(404)
    if request.method == "POST":
        new_date = request.form.get("appointment_date", "")
        new_time = request.form.get("appointment_time", "")
        try:
            new_day = date.fromisoformat(new_date)
            datetime.strptime(new_time, "%H:%M")
            if new_day < date.today():
                raise ValueError
        except ValueError:
            flash("Choose a valid future date and time.", "error")
            return render_template("appointments/reschedule.html", appointment=appointment, today=date.today().isoformat())
        schedule = db.execute(
            """SELECT start_time, slot_minutes FROM doctor_schedules
               WHERE doctor_id = ? AND weekday = ? AND start_time <= ? AND end_time > ?""",
            (appointment["doctor_id"], new_day.weekday(), new_time, new_time),
        ).fetchone()
        minute = int(new_time[:2]) * 60 + int(new_time[3:5])
        start_minute = int(schedule["start_time"][:2]) * 60 + int(schedule["start_time"][3:5]) if schedule else 0
        if not schedule or (minute - start_minute) % schedule["slot_minutes"] != 0:
            flash("That time is outside the doctor's available schedule.", "error")
        else:
            try:
                db.execute("BEGIN IMMEDIATE")
                token = db.execute(
                    """SELECT COALESCE(MAX(token_number), 0) + 1 AS next_token FROM appointments
                       WHERE doctor_id = ? AND appointment_date = ? AND id != ?""",
                    (appointment["doctor_id"], new_date, appointment_id),
                ).fetchone()["next_token"]
                db.execute(
                    """UPDATE appointments SET appointment_date = ?, appointment_time = ?,
                       token_number = ?, status = 'scheduled' WHERE id = ?""",
                    (new_date, new_time, token, appointment_id),
                )
                db.commit()
                flash("Appointment rescheduled with token {}.".format(token), "success")
                return redirect(url_for("appointments.detail", appointment_id=appointment_id))
            except sqlite3.IntegrityError:
                db.rollback()
                flash("That doctor and time slot is already booked.", "error")
    return render_template("appointments/reschedule.html", appointment=appointment, today=date.today().isoformat())
