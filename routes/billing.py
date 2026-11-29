import sqlite3
from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from database.db import get_db
from security import current_user, roles_required


billing_bp = Blueprint("billing", __name__, url_prefix="/billing")


@billing_bp.get("/")
@roles_required("admin", "receptionist", "patient")
def index():
    user = current_user()
    query = """SELECT i.*, p.full_name AS patient_name
               FROM invoices i JOIN patients p ON p.id = i.patient_id"""
    params = []
    if user["role"] == "patient":
        query += " WHERE p.user_id = ?"
        params.append(user["id"])
    query += " ORDER BY i.created_at DESC LIMIT 200"
    invoices = get_db().execute(query, params).fetchall()
    return render_template("billing/index.html", invoices=invoices)


@billing_bp.route("/new", methods=("GET", "POST"))
@roles_required("admin", "receptionist")
def create():
    db = get_db()
    patients = db.execute("SELECT id, full_name FROM patients ORDER BY full_name").fetchall()
    appointments = db.execute(
        """SELECT a.id, a.patient_id, a.appointment_date, a.token_number, p.full_name
           FROM appointments a JOIN patients p ON p.id = a.patient_id
           WHERE a.status != 'cancelled' ORDER BY a.appointment_date DESC LIMIT 200"""
    ).fetchall()
    if request.method == "POST":
        try:
            patient_id = int(request.form.get("patient_id", ""))
            appointment_text = request.form.get("appointment_id", "").strip()
            appointment_id = int(appointment_text) if appointment_text else None
            descriptions = request.form.getlist("description[]")
            quantities = request.form.getlist("quantity[]")
            prices = request.form.getlist("unit_price[]")
            items = []
            total = 0.0
            for index, description in enumerate(descriptions):
                if not description.strip():
                    continue
                quantity = int(quantities[index])
                price = round(float(prices[index]), 2)
                if quantity < 1 or price < 0:
                    raise ValueError
                items.append((description.strip(), quantity, price))
                total = round(total + quantity * price, 2)
            if not items:
                raise ValueError
            if appointment_id:
                appointment = db.execute(
                    "SELECT patient_id FROM appointments WHERE id = ?", (appointment_id,)
                ).fetchone()
                if not appointment or appointment["patient_id"] != patient_id:
                    raise ValueError
        except (ValueError, IndexError):
            flash("Choose a patient and provide at least one valid invoice item.", "error")
            return render_template("billing/form.html", patients=patients, appointments=appointments)

        invoice_number = "INV-{}-{}".format(datetime.now().strftime("%Y%m%d%H%M%S"), uuid_suffix())
        try:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                """INSERT INTO invoices
                   (invoice_number, patient_id, appointment_id, amount_total)
                   VALUES (?, ?, ?, ?)""",
                (invoice_number, patient_id, appointment_id, total),
            )
            for description, quantity, price in items:
                db.execute(
                    """INSERT INTO invoice_items (invoice_id, description, quantity, unit_price)
                       VALUES (?, ?, ?, ?)""",
                    (cursor.lastrowid, description, quantity, price),
                )
            db.commit()
            flash("Invoice created.", "success")
            return redirect(url_for("billing.detail", invoice_id=cursor.lastrowid))
        except sqlite3.IntegrityError:
            db.rollback()
            flash("Invoice could not be created; verify the patient and appointment.", "error")
    return render_template("billing/form.html", patients=patients, appointments=appointments)


def uuid_suffix():
    import uuid

    return uuid.uuid4().hex[:6].upper()


@billing_bp.get("/<int:invoice_id>")
@roles_required("admin", "receptionist", "patient")
def detail(invoice_id):
    db = get_db()
    invoice = db.execute(
        """SELECT i.*, p.full_name AS patient_name, p.phone, p.user_id AS patient_user_id
           FROM invoices i JOIN patients p ON p.id = i.patient_id WHERE i.id = ?""",
        (invoice_id,),
    ).fetchone()
    if not invoice:
        abort(404)
    if current_user()["role"] == "patient" and invoice["patient_user_id"] != current_user()["id"]:
        abort(403)
    items = db.execute("SELECT * FROM invoice_items WHERE invoice_id = ?", (invoice_id,)).fetchall()
    return render_template("billing/detail.html", invoice=invoice, items=items)


@billing_bp.post("/<int:invoice_id>/payment")
@roles_required("admin", "receptionist")
def record_payment(invoice_id):
    db = get_db()
    invoice = db.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    if not invoice:
        abort(404)
    try:
        payment = round(float(request.form.get("payment", "")), 2)
        if payment <= 0 or invoice["amount_paid"] + payment > invoice["amount_total"]:
            raise ValueError
    except ValueError:
        flash("Enter a positive payment not exceeding the outstanding balance.", "error")
        return redirect(url_for("billing.detail", invoice_id=invoice_id))
    paid = round(invoice["amount_paid"] + payment, 2)
    status = "paid" if paid >= invoice["amount_total"] else "partial"
    db.execute(
        "UPDATE invoices SET amount_paid = ?, status = ? WHERE id = ?",
        (paid, status, invoice_id),
    )
    db.commit()
    flash("Payment recorded.", "success")
    return redirect(url_for("billing.detail", invoice_id=invoice_id))
