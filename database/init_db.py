import sqlite3
import sys
from pathlib import Path

from werkzeug.security import generate_password_hash


ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "database" / "hospital.db"


def initialize():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        connection.executescript((ROOT / "database" / "schema.sql").read_text(encoding="utf-8"))
        connection.executescript((ROOT / "database" / "seed_data.sql").read_text(encoding="utf-8"))
        seed_demo_accounts(connection)
        connection.commit()
    finally:
        connection.close()
    print("Database initialized at: {}".format(DB_PATH))
    print("Demo admin login: admin@hospital.local / ChangeMe123!")
    print("Change the demo password before using any non-demo data.")


def seed_demo_accounts(connection):
    demo_accounts = [
        ("admin@hospital.local", "System Admin", "admin"),
        ("reception@hospital.local", "Front Desk", "receptionist"),
        ("doctor@hospital.local", "Dr. Alex Morgan", "doctor"),
        ("lab@hospital.local", "Lab Technician", "lab_tech"),
        ("patient@hospital.local", "Jamie Patient", "patient"),
    ]
    for email, name, role in demo_accounts:
        connection.execute(
            """INSERT OR IGNORE INTO users (email, password_hash, full_name, role)
               VALUES (?, ?, ?, ?)""",
            (email, generate_password_hash("ChangeMe123!"), name, role),
        )

    department_id = connection.execute(
        "SELECT id FROM departments WHERE name = 'General Medicine'"
    ).fetchone()["id"]
    doctor_user_id = connection.execute(
        "SELECT id FROM users WHERE email = 'doctor@hospital.local'"
    ).fetchone()["id"]
    connection.execute(
        """INSERT OR IGNORE INTO doctors
           (user_id, department_id, specialization, consultation_fee)
           VALUES (?, ?, 'General Physician', 500)""",
        (doctor_user_id, department_id),
    )
    doctor_id = connection.execute(
        "SELECT id FROM doctors WHERE user_id = ?", (doctor_user_id,)
    ).fetchone()["id"]
    for weekday in range(6):
        connection.execute(
            """INSERT OR IGNORE INTO doctor_schedules
               (doctor_id, weekday, start_time, end_time, slot_minutes)
               VALUES (?, ?, '09:00', '17:00', 20)""",
            (doctor_id, weekday),
        )

    patient_user_id = connection.execute(
        "SELECT id FROM users WHERE email = 'patient@hospital.local'"
    ).fetchone()["id"]
    connection.execute(
        """INSERT OR IGNORE INTO patients
           (user_id, full_name, age, gender, phone, blood_group, emergency_contact)
           VALUES (?, 'Jamie Patient', 30, 'Unspecified', '5550100', 'O+', '5550101')""",
        (patient_user_id,),
    )


if __name__ == "__main__":
    initialize()
