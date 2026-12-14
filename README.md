# Refuge Network (Flask)
Run: `pip install -r requirements.txt && python -m flask --app app run`. Deploy: connect repo to Render (render.yaml). Set DATA_KEY, ADMIN_PASSWORD.
Layout: `app.py` routes only; business rules in `logic/`; storage, crypto, cache, XML, vectors in `core/`.
Mail: each client entry queues a notification (case code only, no personal data) to OUTBOX_TO. Sending needs SMTP_* env vars; without them it stays queued in /staff.
Offline: on-field forms queue in the browser and replay via /api/v1/sync (idempotent). Roles: admin, staff, field, finance.

## Test database (sci-fi / young-adult characters)
`seeds/scifi_ya.py` holds fictional clients, stock, finance and events drawn from sci-fi and YA books, so tests and demos never touch real client data.
Local: `SEED_TEST_DATA=1 TEST_USER_PASSWORD=choose-one python -m flask --app app run` (logins: `mission-control` staff, `scout` field, `quartermaster` finance, plus `admin`).
Redeploy (test service only): set `SEED_TEST_DATA=1` and `TEST_USER_PASSWORD` in the Render dashboard, then redeploy. Seeding runs once and is skipped if the database already holds any case, so it cannot mix into real data.
To reset a test service, delete `/data/refuge.db` (Render shell) and redeploy. Unset `SEED_TEST_DATA` afterwards if you want a clean production database.
