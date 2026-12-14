# Refuge Network

A small Flask web app for refugee-support organisations: case intake and vetting, check-ins, judicial procedures, inventory and procurement, fulfilment, warehousing, fundraising, events, a simple double-entry ledger and a task board. Personal fields are encrypted at rest, and field staff can work offline.

- **Stack**: Python 3.12, Flask, gunicorn, SQLite (WAL), optional Redis cache, Fernet encryption
- **Hosting**: Docker on [Render.com](https://render.com)
- **Deployment guide (manual, click-by-click)**: **[DEPLOYMENT.md](DEPLOYMENT.md)**

---

## Contents

1. [Features](#features)
2. [Project layout](#project-layout)
3. [Run locally](#run-locally)
4. [Configuration](#configuration)
5. [Deploy to Render](#deploy-to-render)
6. [Roles and access](#roles-and-access)
7. [Offline field work](#offline-field-work)
8. [Notifications](#notifications)
9. [Security notes](#security-notes)
10. [Backups and maintenance](#backups-and-maintenance)
11. [Testing and CI](#testing-and-ci)

---

## Features

- **Case management**: intake with a pseudonymous case code, check-ins, decisions with a **four-eyes rule** (the confirming reviewer must differ from the decider)
- **Vetting rules** in `logic/decision.py` (for example, minors are never denied; high-risk cases require a second reviewer)
- **Judicial procedures, events, warehousing, inventory, procurement, fulfilment, fundraising, task board**
- **Finance**: double-entry journal and statements (`logic/finance.py`)
- **Allocation** of scarce items by priority (`logic/optimize.py`)
- **Import / export** of datasets as CSV or XML (exports mask encrypted fields for non-admins; CSV-injection guard included)
- **XML API** at `/api/v1/<table>` and an idempotent sync endpoint for offline clients
- **Offline-first forms** for field staff (service worker in `static/sw.js`)
- **Queued email notifications** that contain case codes only

## Project layout

```
app.py            Routes only
config.py         Environment configuration (strict in production)
logic/            Business rules: decision, finance, optimize, mailer
core/             Storage and plumbing: db (SQLite + Fernet), cache, vector, xmlio
templates/        page.html (single shared template)
static/           app.css, app.js, sw.js (service worker)
tests/            pytest unit tests for the business rules
Dockerfile        Production image (python:3.12-slim, gunicorn)
render.yaml       Optional Render Blueprint
DEPLOYMENT.md     Manual Render deployment guide
.env.example      Template for environment variables
.gitlab-ci.yml    Tests, bandit, pip-audit
```

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m flask --app app run
```

Open <http://127.0.0.1:5000/login> and sign in as **admin** with password `admin-dev-pass`.

Outside production (`APP_ENV` unset), the app uses insecure development defaults for `SECRET_KEY`, `DATA_KEY` and `ADMIN_PASSWORD` and writes to `./refuge.db`. **Never use these defaults with real data.**

Run it the way production does:

```bash
docker build -t refuge-network .
docker run --rm -p 10000:10000 \
  -e APP_ENV=production -e DB_PATH=/data/refuge.db \
  -e SECRET_KEY=$(python -c "import secrets;print(secrets.token_hex(32))") \
  -e DATA_KEY=$(python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())") \
  -e ADMIN_PASSWORD='a-long-unique-password' \
  -v refuge-data:/data refuge-network
```

Session cookies are `Secure` in production, so sign-in over plain `http://localhost` will not stick. For a local production-mode test, use a browser that treats `localhost` as secure (Chrome and Firefox do) or put a TLS proxy in front.

## Configuration

All configuration is through environment variables (see `.env.example`).

| Variable | Required in production | Purpose |
|---|---|---|
| `APP_ENV` | yes, set to `production` | Strict mode: the app will not start without the secrets below |
| `SECRET_KEY` | yes | Signs login sessions. Use a fixed random value |
| `DATA_KEY` | yes | Fernet key for field-level encryption. **Losing it makes encrypted data unreadable** |
| `ADMIN_PASSWORD` | yes | Password for the first `admin` user, applied on first start only |
| `DB_PATH` | yes on Render | SQLite file path. Use `/data/refuge.db` on the persistent disk |
| `REDIS_URL` | no | Shared cache; falls back to an in-process cache |
| `OUTBOX_TO` | recommended | Recipient for notification emails |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` | no | Email delivery. Without `SMTP_HOST`, messages stay queued |

Generate keys:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # DATA_KEY
python -c "import secrets; print(secrets.token_hex(32))"                                      # SECRET_KEY
```

## Deploy to Render

The full manual walkthrough is in **[DEPLOYMENT.md](DEPLOYMENT.md)**. In short:

1. Push this repository to GitLab, GitHub or Bitbucket.
2. In the Render dashboard, create a **Key Value** instance named `refuge-cache` (region of your choice, policy `allkeys-lru`) and copy its **Internal URL**.
3. Create a **Web Service** from the repository: Language **Docker**, same region, a **paid** instance type, health check path `/healthz`.
4. Add the environment variables above, and a **Disk** named `data` mounted at `/data` (1 GB).
5. Deploy, open `/healthz` (expect `ok`), sign in at `/login`, and create real staff accounts under **/staff**.

Important constraints:

- **SQLite needs the disk.** A free web service has no disk, so data would be lost at every deploy.
- A service with a disk runs **one instance** and deploys with a few seconds of downtime.
- If the first deploy fails with `unable to open database file`, see the permissions fix in [DEPLOYMENT.md → Troubleshooting](DEPLOYMENT.md#database-file-cannot-be-opened).

## Roles and access

| Role | Can access |
|---|---|
| `admin` | Everything, including user creation, unmasked exports, database check/optimize/backup, confirming decisions as the second reviewer |
| `staff` | Cases, check-ins, court, inventory, procurement, fulfilment, warehouses, events, board, fundraising |
| `finance` | Journal, fundraising, procurement, board, events |
| `field` | Cases and check-ins (intake and check-ins from the field, including offline) |

Admins create users at **/staff → Create user** (password of at least 10 characters). Sign-in is limited to 8 attempts per minute per IP. Behind Render's proxy this budget is shared by all users unless you add `ProxyFix` (see [DEPLOYMENT.md](DEPLOYMENT.md#troubleshooting)).

## Offline field work

Field forms are queued in the browser when there is no connection and replayed through `/api/v1/sync` when the device is back online. Replays are idempotent, so duplicates are ignored. Staff should open the app once online after each update, so the service worker refreshes.

## Notifications

Each client entry queues a message (case code only, **no personal data**) addressed to `OUTBOX_TO`. Without `SMTP_*` settings the messages stay queued and are listed under **/staff → Notification outbox**. Press **Flush** to retry sending.

> If `OUTBOX_TO` is not set, the code falls back to a GitLab incoming-mail address hard-coded in `logic/mailer.py`. Set your own address in production.

## Security notes

- Names and notes (cases), check-in notes and court notes are encrypted with Fernet before they reach the database.
- CSRF token on every state-changing request, `HttpOnly`, `SameSite=Lax` and `Secure` session cookies, `Cache-Control: no-store` for signed-in pages.
- Uploads limited to 2 MB and 5,000 rows, XML parsed with `defusedxml`.
- Exports are logged and mask encrypted fields for everyone except admins.
- Store `DATA_KEY` and database backups in **separate** places. Either one alone is useless to an attacker, and both together expose the data.
- CI runs `bandit` and `pip-audit` on every push.

## Backups and maintenance

- **/staff → Database: backup** (admin) downloads a consistent `refuge-backup.db`. Do this on a schedule and keep it off the server.
- **Database: check** runs `PRAGMA integrity_check`; **Database: optimize** runs `PRAGMA optimize` and `VACUUM`.
- Render also snapshots the disk daily (7-day retention), but that restores the whole disk at once and is not a replacement for your own backups.
- Back up `DATA_KEY` separately from the database.

## Testing and CI

```bash
pip install -r requirements.txt pytest
pytest -q
```

`.gitlab-ci.yml` runs `bandit`, `pip-audit` and `pytest` on every push.
