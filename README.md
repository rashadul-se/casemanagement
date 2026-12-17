# Refuge Network (Flask)
Run: `pip install -r requirements.txt && python -m flask --app app run`. Deploy: connect repo to Render (render.yaml). Set DATA_KEY, ADMIN_PASSWORD.
Layout: `app.py` routes only; business rules in `logic/`; storage, crypto, cache, XML, vectors in `core/`.
Mail: each client entry queues a notification (case code only, no personal data) to OUTBOX_TO. Sending needs SMTP_* env vars; without them it stays queued in /staff.
Offline: on-field forms queue in the browser and replay via /api/v1/sync (idempotent). Roles: admin, staff, field, finance.
