# AyurGenix AI API

This FastAPI application exposes `/api/v1` and uses SQLite with foreign keys enabled. Alembic owns the schema. Uploaded records and local databases stay outside Git.

## Local setup

Run in PowerShell from the repository root. Use the same hostname for both apps; the commands below use `localhost`.

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.create_admin
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

If the Windows launcher points to another Python version, invoke the Python 3.12 executable directly. Administrator provisioning prompts for credentials. Public registration creates patients and doctors. Doctors require a human credential check and recorded evidence before approval.

In a second terminal, from the repository root:

```powershell
cd frontend
npm.cmd ci
Copy-Item .env.example .env.local
npm.cmd run dev
```

Open `http://localhost:5173`. API documentation is at `http://localhost:8000/api/v1/docs`. The frontend example already points at `http://localhost:8000/api/v1`. If Vite uses another port, update `AYUR_FRONTEND_ORIGINS` before restarting the backend.

## Verification

From `backend/`, run `.\.venv\Scripts\python.exe -m pytest` and `.\.venv\Scripts\python.exe -m alembic check`. Tests migrate an isolated SQLite database and isolate uploaded files. From `frontend/`, run `npm.cmd test` and `npm.cmd run build`.

## Integration boundaries

- Stage A contains a dataset-quality report and an unfitted symptom preprocessor. The backend can save a consented assessment and report model unavailability. It cannot make a diagnosis, produce model metrics, run retraining or activate a clinical pipeline without independently evaluated, approved Stage A artifacts. No clinician-approved automated safety rules or knowledge entries are shipped.
- Doctor discovery uses active, approved accounts. Optional matching factors are renormalized over available data. The weights are discovery preferences. Missing clinical mappings fall back to general discovery.
- Consultations authorize private conversations. The WebSocket sends change notifications after rechecking the current session and membership. Message content and attachments use separately authenticated HTTP endpoints. Appointment times use Asia/Colombo. In-app status updates are available. Scheduled appointment reminders are unavailable.
- Password-reset delivery requires SMTP with STARTTLS. The reset endpoint returns service unavailable when email is unconfigured.
- Before handling real medical records, configure HTTPS, `AYUR_SECURE_COOKIES=true`, explicit origins, encrypted private storage and backups, a retention process, and qualified privacy and clinical review. Put the public frontend and API on the same site. Set `AYUR_UPLOAD_SCANNER` to a trusted executable that accepts a file path and exits zero only for clean content. Secure-cookie mode rejects uploads when the scanner is unconfigured.
- Rate limits are per backend process. A multi-worker deployment needs a shared rate limiter and local development settings should remain confined to development.
