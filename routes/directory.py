from flask import Blueprint, render_template

from database.db import get_db
from security import roles_required


directory_bp = Blueprint("directory", __name__, url_prefix="/directory")


@directory_bp.get("/")
@roles_required("admin", "receptionist", "doctor", "lab_tech", "patient")
def index():
    doctors = get_db().execute(
        """SELECT d.*, u.full_name, dep.name AS department_name, dep.description,
                  group_concat(
                    CASE s.weekday
                      WHEN 0 THEN 'Mon' WHEN 1 THEN 'Tue' WHEN 2 THEN 'Wed'
                      WHEN 3 THEN 'Thu' WHEN 4 THEN 'Fri' WHEN 5 THEN 'Sat'
                      WHEN 6 THEN 'Sun' END || ' ' || s.start_time || '-' || s.end_time,
                    ', '
                  ) AS schedule
           FROM doctors d JOIN users u ON u.id = d.user_id
           JOIN departments dep ON dep.id = d.department_id
           LEFT JOIN doctor_schedules s ON s.doctor_id = d.id
           WHERE dep.active = 1 GROUP BY d.id ORDER BY dep.name, u.full_name"""
    ).fetchall()
    departments = get_db().execute(
        "SELECT * FROM departments WHERE active = 1 ORDER BY name"
    ).fetchall()
    return render_template("directory/index.html", doctors=doctors, departments=departments)
