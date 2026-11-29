import sqlite3
from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from database.db import get_db
from security import current_user, roles_required


admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
ROLES = ("admin", "receptionist", "doctor", "lab_tech", "patient")


@admin_bp.get("/")
@roles_required("admin")
def index():
    db = get_db()
    departments = db.execute("SELECT * FROM departments ORDER BY name").fetchall()
    doctors = db.execute(
        """SELECT d.*, u.full_name, u.email, dep.name AS department_name
           FROM doctors d JOIN users u ON u.id = d.user_id
           JOIN departments dep ON dep.id = d.department_id ORDER BY u.full_name"""
    ).fetchall()
    schedules = db.execute(
        """SELECT s.*, u.full_name AS doctor_name FROM doctor_schedules s
           JOIN doctors d ON d.id = s.doctor_id JOIN users u ON u.id = d.user_id
           ORDER BY u.full_name, s.weekday, s.start_time"""
    ).fetchall()
    users = db.execute("SELECT id, email, full_name, phone, role, active FROM users ORDER BY full_name").fetchall()
    rates = db.execute("SELECT * FROM rates ORDER BY name").fetchall()
    return render_template(
        "admin/index.html", departments=departments, doctors=doctors,
        schedules=schedules, users=users, rates=rates, roles=ROLES
    )


@admin_bp.post("/departments")
@roles_required("admin")
def create_department():
    name = request.form.get("name", "").strip()
    if not name:
        flash("Department name is required.", "error")
    else:
        try:
            get_db().execute(
                "INSERT INTO departments (name, description) VALUES (?, ?)",
                (name, request.form.get("description", "").strip()),
            )
            get_db().commit()
            flash("Department created.", "success")
        except sqlite3.IntegrityError:
            flash("A department with that name already exists.", "error")
    return redirect(url_for("admin.index"))


@admin_bp.post("/departments/<int:department_id>/update")
@roles_required("admin")
def update_department(department_id):
    name = request.form.get("name", "").strip()
    active = 1 if request.form.get("active") == "1" else 0
    if not name:
        flash("Department name is required.", "error")
    else:
        try:
            cursor = get_db().execute(
                "UPDATE departments SET name = ?, description = ?, active = ? WHERE id = ?",
                (name, request.form.get("description", "").strip(), active, department_id),
            )
            get_db().commit()
            flash("Department updated." if cursor.rowcount else "Department not found.", "success" if cursor.rowcount else "error")
        except sqlite3.IntegrityError:
            flash("A department with that name already exists.", "error")
    return redirect(url_for("admin.index"))


@admin_bp.post("/users")
@roles_required("admin")
def create_user():
    name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    role = request.form.get("role", "")
    if not name or not email or len(password) < 12 or role not in ROLES or role == "doctor":
        flash("Provide name, email, a valid role, and a password of at least 12 characters.", "error")
        return redirect(url_for("admin.index"))
    db = get_db()
    try:
        cursor = db.execute(
            """INSERT INTO users (full_name, email, phone, password_hash, role)
               VALUES (?, ?, ?, ?, ?)""",
            (name, email, request.form.get("phone", "").strip(),
             generate_password_hash(password), role),
        )
        if role == "patient":
            db.execute(
                "INSERT INTO patients (user_id, full_name, phone) VALUES (?, ?, ?)",
                (cursor.lastrowid, name, request.form.get("phone", "").strip()),
            )
        db.commit()
        flash("User account created.", "success")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("That email address is already in use.", "error")
    return redirect(url_for("admin.index"))


@admin_bp.post("/users/<int:user_id>/update")
@roles_required("admin")
def update_user(user_id):
    role = request.form.get("role", "")
    name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip()
    phone = request.form.get("phone", "").strip()
    password = request.form.get("password", "")
    active = 1 if request.form.get("active") == "1" else 0
    if role not in ROLES or not name or "@" not in email or (password and len(password) < 12):
        flash("Enter a valid name, email, role, and optional password of at least 12 characters.", "error")
    elif user_id == current_user()["id"] and (role != "admin" or not active):
        flash("You cannot deactivate or demote your own administrator account.", "error")
    elif get_db().execute("SELECT 1 FROM doctors WHERE user_id = ?", (user_id,)).fetchone() and role != "doctor":
        flash("Update doctor accounts through the doctor directory; their role must remain Doctor.", "error")
    elif get_db().execute("SELECT 1 FROM patients WHERE user_id = ?", (user_id,)).fetchone() and role != "patient":
        flash("This account is linked to a patient record; its role must remain Patient.", "error")
    elif role == "doctor" and not get_db().execute(
        "SELECT 1 FROM doctors WHERE user_id = ?", (user_id,)
    ).fetchone():
        flash("Create doctor accounts through the doctor directory so the doctor profile is linked.", "error")
    elif role == "patient" and not get_db().execute(
        "SELECT 1 FROM patients WHERE user_id = ?", (user_id,)
    ).fetchone():
        flash("Create patient accounts with the Patient role from the user form.", "error")
    else:
        try:
            if password:
                cursor = get_db().execute(
                    """UPDATE users SET full_name = ?, email = ?, phone = ?, role = ?,
                       active = ?, password_hash = ? WHERE id = ?""",
                    (name, email, phone, role, active, generate_password_hash(password), user_id),
                )
            else:
                cursor = get_db().execute(
                    """UPDATE users SET full_name = ?, email = ?, phone = ?, role = ?,
                       active = ? WHERE id = ?""",
                    (name, email, phone, role, active, user_id),
                )
            if cursor.rowcount:
                get_db().execute(
                    "UPDATE patients SET full_name = ?, phone = ? WHERE user_id = ?",
                    (name, phone, user_id),
                )
            get_db().commit()
            flash("User updated." if cursor.rowcount else "User not found.", "success" if cursor.rowcount else "error")
        except sqlite3.IntegrityError:
            get_db().rollback()
            flash("That email address is already in use.", "error")
    return redirect(url_for("admin.index"))


@admin_bp.post("/doctors")
@roles_required("admin")
def create_doctor():
    name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    specialization = request.form.get("specialization", "").strip()
    try:
        department_id = int(request.form.get("department_id", ""))
        fee = float(request.form.get("consultation_fee", ""))
        if fee < 0 or len(password) < 12 or not name or not email or not specialization:
            raise ValueError
    except ValueError:
        flash("Enter valid doctor details and a password of at least 12 characters.", "error")
        return redirect(url_for("admin.index"))
    db = get_db()
    try:
        cursor = db.execute(
            """INSERT INTO users (full_name, email, phone, password_hash, role)
               VALUES (?, ?, ?, ?, 'doctor')""",
            (name, email, request.form.get("phone", "").strip(), generate_password_hash(password)),
        )
        db.execute(
            """INSERT INTO doctors (user_id, department_id, specialization, consultation_fee)
               VALUES (?, ?, ?, ?)""",
            (cursor.lastrowid, department_id, specialization, fee),
        )
        db.commit()
        flash("Doctor account created.", "success")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("Email or department is invalid, or the email is already in use.", "error")
    return redirect(url_for("admin.index"))


@admin_bp.post("/doctors/<int:doctor_id>/update")
@roles_required("admin")
def update_doctor(doctor_id):
    try:
        fee = float(request.form.get("consultation_fee", ""))
        department_id = int(request.form.get("department_id", ""))
        status = request.form.get("availability_status", "")
        if fee < 0 or status not in ("available", "leave", "unavailable"):
            raise ValueError
    except ValueError:
        flash("Enter a valid fee, department, and availability status.", "error")
        return redirect(url_for("admin.index"))
    cursor = get_db().execute(
        """UPDATE doctors SET department_id = ?, specialization = ?,
           consultation_fee = ?, availability_status = ? WHERE id = ?""",
        (department_id, request.form.get("specialization", "").strip(), fee, status, doctor_id),
    )
    get_db().commit()
    flash("Doctor updated." if cursor.rowcount else "Doctor not found.", "success" if cursor.rowcount else "error")
    return redirect(url_for("admin.index"))


@admin_bp.post("/schedules")
@roles_required("admin")
def create_schedule():
    try:
        doctor_id = int(request.form.get("doctor_id", ""))
        weekday = int(request.form.get("weekday", ""))
        slot = int(request.form.get("slot_minutes", "20"))
        start = request.form.get("start_time", "")
        end = request.form.get("end_time", "")
        start_time = datetime.strptime(start, "%H:%M").time()
        end_time = datetime.strptime(end, "%H:%M").time()
        if weekday not in range(7) or slot not in range(5, 241) or start_time >= end_time:
            raise ValueError
    except ValueError:
        flash("Enter a valid weekday, time range, and slot length.", "error")
        return redirect(url_for("admin.index"))
    try:
        get_db().execute(
            """INSERT INTO doctor_schedules
               (doctor_id, weekday, start_time, end_time, slot_minutes) VALUES (?, ?, ?, ?, ?)""",
            (doctor_id, weekday, start, end, slot),
        )
        get_db().commit()
        flash("Schedule added.", "success")
    except sqlite3.IntegrityError:
        flash("The doctor or schedule is invalid, or that schedule already exists.", "error")
    return redirect(url_for("admin.index"))


@admin_bp.post("/schedules/<int:schedule_id>/delete")
@roles_required("admin")
def delete_schedule(schedule_id):
    cursor = get_db().execute("DELETE FROM doctor_schedules WHERE id = ?", (schedule_id,))
    get_db().commit()
    flash("Schedule deleted." if cursor.rowcount else "Schedule not found.", "success" if cursor.rowcount else "error")
    return redirect(url_for("admin.index"))


@admin_bp.post("/schedules/<int:schedule_id>/update")
@roles_required("admin")
def update_schedule(schedule_id):
    try:
        doctor_id = int(request.form.get("doctor_id", ""))
        weekday = int(request.form.get("weekday", ""))
        slot = int(request.form.get("slot_minutes", "20"))
        start = request.form.get("start_time", "")
        end = request.form.get("end_time", "")
        start_time = datetime.strptime(start, "%H:%M").time()
        end_time = datetime.strptime(end, "%H:%M").time()
        if weekday not in range(7) or slot not in range(5, 241) or start_time >= end_time:
            raise ValueError
    except ValueError:
        flash("Enter a valid weekday, time range, and slot length.", "error")
        return redirect(url_for("admin.index"))
    try:
        cursor = get_db().execute(
            """UPDATE doctor_schedules SET doctor_id = ?, weekday = ?, start_time = ?,
               end_time = ?, slot_minutes = ? WHERE id = ?""",
            (doctor_id, weekday, start, end, slot, schedule_id),
        )
        get_db().commit()
        flash("Schedule updated." if cursor.rowcount else "Schedule not found.", "success" if cursor.rowcount else "error")
    except sqlite3.IntegrityError:
        flash("The doctor or schedule is invalid, or that schedule already exists.", "error")
    return redirect(url_for("admin.index"))


@admin_bp.post("/rates")
@roles_required("admin")
def create_rate():
    name = request.form.get("name", "").strip()
    try:
        amount = float(request.form.get("amount", ""))
        if amount < 0 or not name:
            raise ValueError
    except ValueError:
        flash("Enter a rate name and a non-negative amount.", "error")
        return redirect(url_for("admin.index"))
    try:
        get_db().execute("INSERT INTO rates (name, amount) VALUES (?, ?)", (name, amount))
        get_db().commit()
        flash("Rate created.", "success")
    except sqlite3.IntegrityError:
        flash("A rate with that name already exists.", "error")
    return redirect(url_for("admin.index"))


@admin_bp.post("/rates/<int:rate_id>/update")
@roles_required("admin")
def update_rate(rate_id):
    try:
        amount = float(request.form.get("amount", ""))
        if amount < 0:
            raise ValueError
    except ValueError:
        flash("Enter a non-negative amount.", "error")
        return redirect(url_for("admin.index"))
    cursor = get_db().execute(
        "UPDATE rates SET amount = ?, active = ? WHERE id = ?",
        (amount, 1 if request.form.get("active") == "1" else 0, rate_id),
    )
    get_db().commit()
    flash("Rate updated." if cursor.rowcount else "Rate not found.", "success" if cursor.rowcount else "error")
    return redirect(url_for("admin.index"))
