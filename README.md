# CarePoint Hospital Management System

A modular Flask + SQLite demonstration app with role-based access for administrators, receptionists, doctors, lab technicians, and patients.

> **Demo-only warning:** this app is not production-ready and must not be used to store real patient information or make clinical decisions. It does not provide production-grade privacy compliance, audit logging, backup/restore, security monitoring, or deployment hardening.

## Features

- Role-based sign-in and session handling
- Departments, doctor directory, consultation fees, availability, and weekly schedules
- Patient registration and basic medical history
- Appointment scheduling, tokens, queue states, cancellation, and rescheduling
- Doctor consultation notes, prescriptions, and laboratory orders
- Lab workflow and PDF/image/text report upload and download
- Invoice line items, partial/full payment status, and printable receipts
- Admin dashboard, patient/appointment search, and CRUD management for departments, doctors, schedules, users, and rates

## Windows setup (PowerShell)

Run these commands from the project folder:

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python database\init_db.py
python app.py
```

If PowerShell blocks environment activation, either use `venv\Scripts\python.exe` for the commands or follow your organization's policy for enabling local scripts. The app is then available at <http://127.0.0.1:5000>.

The database is created at `database\hospital.db`. To start with a fresh demo database, stop the app and remove that specific file before running the initializer again.

## Seeded demo accounts

All seeded users use the initial demo password `ChangeMe123!`:

| Role | Email |
| --- | --- |
| Administrator | `admin@hospital.local` |
| Receptionist | `reception@hospital.local` |
| Doctor | `doctor@hospital.local` |
| Lab technician | `lab@hospital.local` |
| Patient | `patient@hospital.local` |

Change/remove seeded credentials before handling any non-demo data. The admin interface allows creating and updating accounts, resetting passwords, and disabling users. Linked records are disabled rather than hard-deleted to preserve their history.

## Configuration

- `SECRET_KEY`: set a long, random value outside development; otherwise a temporary random key is generated at app startup.
- `HMS_DATABASE`: optional SQLite database path.
- `HMS_UPLOAD_FOLDER`: optional lab report storage path (defaults to the private `instance\reports` folder, outside Flask's public static directory).
- `PORT`: optional local development server port (defaults to `5000`).
- `FLASK_DEBUG=1`: enables Flask debug mode; development only.

Uploads are limited to 10 MB per request and accepted by extension for PDF, PNG, JPG/JPEG, and TXT. For a real deployment, inspect file content, apply malware scanning and access logging, and use a security/privacy review.
