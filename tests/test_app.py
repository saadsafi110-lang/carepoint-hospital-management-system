import io
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from app import create_app
from database.db import get_db
from database.init_db import ROOT, seed_demo_accounts


class HospitalAppTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp.name) / "test.db"
        self.upload_path = Path(self.temp.name) / "reports"
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript((ROOT / "database" / "schema.sql").read_text(encoding="utf-8"))
        connection.executescript((ROOT / "database" / "seed_data.sql").read_text(encoding="utf-8"))
        seed_demo_accounts(connection)
        connection.commit()
        connection.close()

        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "DATABASE_PATH": str(self.database_path),
                "UPLOAD_FOLDER": str(self.upload_path),
            }
        )
        self.admin, self.admin_csrf = self.login("admin@hospital.local")

    def tearDown(self):
        self.temp.cleanup()

    def login(self, email):
        client = self.app.test_client()
        client.get("/auth/login")
        with client.session_transaction() as session:
            csrf = session["_csrf_token"]
        response = client.post(
            "/auth/login",
            data={"email": email, "password": "ChangeMe123!", "csrf_token": csrf},
        )
        self.assertEqual(response.status_code, 302)
        client.get("/dashboard/")
        with client.session_transaction() as session:
            csrf = session["_csrf_token"]
        return client, csrf

    def test_role_access_and_csrf(self):
        anonymous = self.app.test_client()
        self.assertEqual(anonymous.get("/admin/").status_code, 302)
        self.assertEqual(
            self.admin.post("/admin/departments", data={"name": "No token"}).status_code,
            400,
        )
        patient, _csrf = self.login("patient@hospital.local")
        self.assertEqual(patient.get("/admin/").status_code, 403)

    def test_admin_can_update_schedule_and_account(self):
        with self.app.app_context():
            schedule = get_db().execute("SELECT * FROM doctor_schedules LIMIT 1").fetchone()
            lab_user = get_db().execute(
                "SELECT id FROM users WHERE email = 'lab@hospital.local'"
            ).fetchone()
        response = self.admin.post(
            "/admin/schedules/{}/update".format(schedule["id"]),
            data={
                "csrf_token": self.admin_csrf,
                "doctor_id": str(schedule["doctor_id"]),
                "weekday": str(schedule["weekday"]),
                "start_time": "10:00",
                "end_time": "17:00",
                "slot_minutes": "30",
            },
        )
        self.assertEqual(response.status_code, 302)
        response = self.admin.post(
            "/admin/users/{}/update".format(lab_user["id"]),
            data={
                "csrf_token": self.admin_csrf,
                "full_name": "Updated Lab Technician",
                "email": "lab-updated@hospital.local",
                "phone": "5550123",
                "role": "lab_tech",
                "active": "1",
                "password": "NewDemoPassword123",
            },
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            updated_schedule = get_db().execute(
                "SELECT * FROM doctor_schedules WHERE id = ?", (schedule["id"],)
            ).fetchone()
            updated_user = get_db().execute(
                "SELECT full_name, email, phone FROM users WHERE id = ?", (lab_user["id"],)
            ).fetchone()
        self.assertEqual(updated_schedule["slot_minutes"], 30)
        self.assertEqual(updated_user["email"], "lab-updated@hospital.local")

    def test_consultation_lab_billing_and_patient_isolation(self):
        response = self.admin.post(
            "/patients/new",
            data={
                "csrf_token": self.admin_csrf,
                "full_name": "Test Patient",
                "age": "42",
                "gender": "Unspecified",
                "phone": "5550199",
            },
        )
        self.assertEqual(response.status_code, 302)
        patient_id = int(response.location.rsplit("/", 1)[1])

        appointment_day = date.today() + timedelta(days=1)
        while appointment_day.weekday() == 6:
            appointment_day += timedelta(days=1)
        response = self.admin.post(
            "/appointments/new",
            data={
                "csrf_token": self.admin_csrf,
                "patient_id": str(patient_id),
                "doctor_id": "1",
                "appointment_date": appointment_day.isoformat(),
                "appointment_time": "09:00",
                "reason": "Demo visit",
            },
        )
        self.assertEqual(response.status_code, 302)
        appointment_id = int(response.location.rsplit("/", 1)[1])

        response = self.admin.post(
            "/consultations/{}".format(appointment_id),
            data={
                "csrf_token": self.admin_csrf,
                "chief_complaint": "Cough",
                "diagnosis": "Demo diagnosis",
                "medication[]": ["Demo medicine"],
                "dosage[]": ["Once daily"],
                "instructions[]": ["For three days"],
                "lab_test[]": ["CBC"],
            },
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            order_id = get_db().execute("SELECT id FROM lab_orders").fetchone()["id"]

        lab, lab_csrf = self.login("lab@hospital.local")
        response = lab.post(
            "/lab/{}/upload".format(order_id),
            data={
                "csrf_token": lab_csrf,
                "report": (io.BytesIO(b"demo result"), "result.txt"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            report_id = get_db().execute("SELECT id FROM lab_reports").fetchone()["id"]
        report_response = lab.get("/lab/reports/{}".format(report_id))
        self.assertEqual(report_response.status_code, 200)

        response = self.admin.post(
            "/billing/new",
            data={
                "csrf_token": self.admin_csrf,
                "patient_id": str(patient_id),
                "description[]": ["Consultation"],
                "quantity[]": ["1"],
                "unit_price[]": ["250.50"],
            },
        )
        self.assertEqual(response.status_code, 302)
        invoice_id = int(response.location.rsplit("/", 1)[1])
        response = self.admin.post(
            "/billing/{}/payment".format(invoice_id),
            data={"csrf_token": self.admin_csrf, "payment": "100.25"},
        )
        self.assertEqual(response.status_code, 302)

        patient, _csrf = self.login("patient@hospital.local")
        self.assertEqual(patient.get("/billing/{}".format(invoice_id)).status_code, 403)
        self.assertEqual(patient.get("/lab/reports/{}".format(report_id)).status_code, 403)
        self.assertEqual(patient.get("/consultations/{}".format(appointment_id)).status_code, 403)
        self.assertEqual(report_response.data, b"demo result")
        report_response.close()
        stored_report = next(self.upload_path.iterdir())
        self.assertNotIn(str(self.app.static_folder), str(stored_report))


if __name__ == "__main__":
    unittest.main()
