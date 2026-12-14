# Deploying Refuge Network on Render.com (manual, click-by-click)

This guide sets the app up **by hand in the Render dashboard**. It does not use the `render.yaml` Blueprint. If you prefer the Blueprint route, see [Appendix A](#appendix-a-blueprint-alternative).

**What you will end up with**

| Piece | Render resource | Why |
|---|---|---|
| The Flask app (Docker + gunicorn) | **Web Service** | Serves the site and API |
| SQLite database file | **Persistent Disk** mounted at `/data` | Keeps data across deploys and restarts |
| Cache (optional) | **Key Value** instance (Redis-compatible) | Caches dashboard stats. The app falls back to an in-process cache if it is missing |

Total time: about 20 minutes. Do the steps in order.

---

## 0. Before you start

You need:

1. A **Render account** (<https://dashboard.render.com>), with a payment method added. The persistent disk is only available on **paid** web service instance types, and the app stores its data in SQLite on that disk. See [Cost and plan notes](#cost-and-plan-notes).
2. The project **in a Git repository** that Render can read: GitLab, GitHub or Bitbucket. (The project ships a `.gitlab-ci.yml`, so GitLab is the natural choice.) Render deploys from Git, not from a zip upload.
3. Python 3 on your own computer, to generate two secrets (Step 1). Docker works too.

### 0.1 Push the code to Git

```bash
unzip refuge-network.zip -d refuge-network && cd refuge-network
git init -b main
git add .
git commit -m "Initial commit"
git remote add origin <your-repo-url>
git push -u origin main
```

Never commit a real `.env` file. Only `.env.example` belongs in the repository.

---

## 1. Generate your secrets (on your computer)

You need two values. Keep them in a password manager.

**DATA_KEY**: the Fernet key that encrypts names, case notes, check-in notes and court notes.

```bash
pip install cryptography
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

No Python? Use Docker:

```bash
docker run --rm python:3.12-slim sh -c "pip install -q cryptography && python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"
```

**SECRET_KEY**: signs login sessions.

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

You also need to choose an **ADMIN_PASSWORD**: long and unique, at least 10 characters.

> ⚠️ **Back up DATA_KEY now.** If it is lost or changed, every encrypted field is shown as `[unreadable]` and cannot be recovered. Treat it like the database itself.

> ⚠️ **ADMIN_PASSWORD is used once.** The `admin` user is created only when the `users` table is empty (first start). Changing the variable later does **not** change the password. After first login, create real staff accounts in **/staff → Create user**.

---

## 2. Create the Key Value (cache) instance

Create this first, because the web service needs its address.

1. Open the Render dashboard and click **+ New** (top right), then **Key Value**.
2. Fill in:
   - **Name**: `refuge-cache`
   - **Region**: pick the one closest to your users. **Remember it: the web service must use the same region.**
   - **Maxmemory Policy**: `allkeys-lru` (this is a cache, so old entries can be evicted)
   - **Persistence Mode**: leave the default
   - **Instance Type**: **Free** is fine. It does not keep data across restarts, which does not matter for a cache.
3. Click **Create Key Value**.
4. Wait until the status shows **Available**.
5. On the instance page, under **Connections**, find the **Internal Key Value URL** (it looks like `redis://red-xxxxxxxx:6379`). Click the copy icon and keep it for Step 3.
6. Leave external access **off**. Do not add an IP allow-list entry. Only your Render services in the same region need to reach it, through the internal URL.

> The cache is optional. If you skip it, leave `REDIS_URL` out in Step 3 and the app keeps a per-process cache instead. Dashboard numbers then refresh per worker rather than shared.

---

## 3. Create the Web Service

1. Click **+ New**, then **Web Service**.
2. **Source Code**: choose **Git Provider**. Connect your GitLab/GitHub/Bitbucket account if asked, select the repository, and click **Connect**.
3. Fill in the form:

   | Field | Value |
   |---|---|
   | **Name** | `refuge-network` (this becomes `refuge-network.onrender.com`; if taken, Render adds a suffix) |
   | **Project / Environment** | Leave the default, or choose your own |
   | **Language** | **Docker** |
   | **Branch** | `main` |
   | **Region** | **Same region as the Key Value instance** |
   | **Root Directory** | leave blank |
   | **Instance Type** | **Starter** or higher (anything paid; required for the disk) |

4. Scroll to **Environment Variables** and click **Add Environment Variable** for each row below. (You can also use **Add from .env** and paste them in bulk.)

   | Key | Value | Notes |
   |---|---|---|
   | `APP_ENV` | `production` | Turns on strict mode: the app refuses to start without the three secrets below, and marks session cookies `Secure` |
   | `DB_PATH` | `/data/refuge.db` | Must sit inside the disk mount path from step 5 |
   | `SECRET_KEY` | *(from Step 1)* | |
   | `DATA_KEY` | *(from Step 1)* | |
   | `ADMIN_PASSWORD` | *(your choice)* | Used on first start only |
   | `REDIS_URL` | *(Internal Key Value URL from Step 2)* | Optional |
   | `OUTBOX_TO` | `ops@your-domain.org` | **Set this deliberately.** See the warning below |

   Optional email delivery (see [Section 6](#6-email-notifications-optional)): `SMTP_HOST`, `SMTP_PORT` (`587`), `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`.

   > ⚠️ **About `OUTBOX_TO`:** if you do not set it, notifications default to a GitLab incoming-mail address that is hard-coded in the project (`logic/mailer.py`). Every new client entry queues a message there. Messages contain only the case code, never personal data, but set the address you actually want.

5. Click **Advanced** and set:
   - **Health Check Path**: `/healthz`
   - **Dockerfile Path**: `./Dockerfile` (the default)
   - **Auto-Deploy**: **On Commit** (or **Off** if you want to deploy manually, which is safer for production)
   - **Add Disk** (do this now, or later as in Step 4):
     - **Name**: `data`
     - **Mount Path**: `/data`
     - **Size**: `1` GB is plenty to start. It can be increased later, never decreased.
6. Click **Deploy Web Service**.

Render now builds the Docker image and starts it. Watch the **Logs** tab. A good start ends with lines like:

```
[INFO] Starting gunicorn 22.0.0
[INFO] Listening at: http://0.0.0.0:10000
[INFO] Booting worker with pid: ...
```

and the service status turns **Live**.

> 🔴 **If the logs show `sqlite3.OperationalError: unable to open database file`**, the disk is mounted but the non-root `app` user cannot write to it. Go straight to [Troubleshooting → Database file cannot be opened](#database-file-cannot-be-opened).

---

## 4. Adding the disk later (if you skipped it in Step 3)

1. Open the web service, then **Disks** in the left menu.
2. Click **Add Disk**.
3. **Name** `data`, **Mount Path** `/data`, **Size** `1` GB.
4. Click **Save**. Render triggers a new deploy to attach it.

Notes from Render's disk rules:
- A service with a disk runs **one instance only**. You cannot scale it horizontally.
- Deploys are **not zero-downtime**: the old instance stops before the new one starts, so expect a few seconds of unavailability on each deploy.
- Render snapshots the disk every 24 hours and keeps snapshots for 7 days. Restoring a snapshot rolls back the whole disk. Do not rely on it as your only backup (see [Section 7](#7-backups)).

---

## 5. Verify the deployment

1. Open the service page and click the URL at the top (`https://refuge-network.onrender.com`).
2. Visit `/healthz`. You should see `ok`.
3. Go to `/login` and sign in as **admin** with your `ADMIN_PASSWORD`.
4. Open **/staff**. Check that:
   - You can create a user (**Create user**).
   - **Database: check** returns `ok`.
5. Add one test case, then **redeploy** (**Manual Deploy → Deploy latest commit**) and confirm the case is still there. This proves the disk is working.
6. Confirm the cache: in the web service **Logs**, there should be no Redis errors. (The app silently falls back to in-memory caching if Redis is unreachable, so this check only proves the absence of errors. A mismatched region is the usual cause. See Troubleshooting.)

Then **delete the test case** and set up real staff accounts.

---

## 6. Email notifications (optional)

Each client entry queues a notification (case code only) in the `outbox` table. Without SMTP settings the messages simply stay **queued** and are visible under **/staff → Notification outbox**. Nothing breaks.

To send them, add these environment variables to the web service (**Environment** tab), then save (Render redeploys):

| Key | Example |
|---|---|
| `SMTP_HOST` | `smtp.your-provider.com` |
| `SMTP_PORT` | `587` (the app uses STARTTLS) |
| `SMTP_USER` | your SMTP username |
| `SMTP_PASS` | your SMTP password or API key |
| `SMTP_FROM` | `noreply@your-domain.org` |

Use a transactional email provider (Postmark, SendGrid, Mailgun, Amazon SES, and so on). Staff can press **/staff → Send queued notifications → Flush** at any time to retry.

---

## 7. Backups

The disk snapshot is a safety net, not a backup plan. Do both of these:

1. **Regular database download.** Sign in as admin, open **/staff**, and click **Database: backup**. The file `refuge-backup.db` downloads. Store it somewhere encrypted and off Render. Do this on a schedule (weekly at minimum, daily for active periods).
2. **Keep `DATA_KEY` backed up separately.** The `.db` file and the key are both needed to read names and notes. Store them in different places.

To restore: stop the service (**Suspend**), open **Shell** on a new deploy or use a one-off job to replace `/data/refuge.db` with the backup, then resume. If you are unsure, restore a **disk snapshot** from the **Disks** page instead.

---

## 8. Custom domain (optional)

1. Open the web service, then **Settings → Custom Domains → Add Custom Domain**.
2. Enter `refuge.your-domain.org`.
3. At your DNS provider, create the **CNAME** record Render shows (`refuge.your-domain.org → refuge-network.onrender.com`).
4. Back in Render, click **Verify**. A free TLS certificate is issued automatically.

HTTPS is mandatory in production, because session cookies are marked `Secure`.

---

## 9. Everyday operations

| Task | Where |
|---|---|
| View logs | Web service → **Logs** |
| Change a setting or secret | Web service → **Environment** → edit → **Save, rebuild, and deploy** |
| Deploy the latest commit | **Manual Deploy → Deploy latest commit** |
| Roll back | **Events** (or **Deploys**) → pick a previous deploy → **Rollback** |
| Restart | **Manual Deploy → Restart service** |
| Check uptime | The service page and the `/healthz` check |
| Increase disk | **Disks → edit → increase size** (no decrease) |

---

## Cost and plan notes

- **Web service**: must be a paid instance type, because only paid services can attach a disk. A free web service would lose its SQLite file on every deploy and restart.
- **Persistent disk**: billed per GB per month on top of the instance.
- **Key Value**: the Free instance works for a cache. A paid one adds persistence, which this app does not need.

Check current prices at <https://render.com/pricing>, since they change.

---

## Troubleshooting

### Database file cannot be opened

**Symptom** in the logs: `sqlite3.OperationalError: unable to open database file`, or `PermissionError: /data`.

**Cause**: the `Dockerfile` runs the app as a non-root user (`app`). The `chown app /data` in the Dockerfile applies to the image's own folder, but a Render disk is mounted **over** `/data` at runtime and may be owned by root, so the `app` user cannot write there. (This is a known pattern with non-root containers and mounted volumes. I could not confirm the exact ownership behaviour from Render's disk documentation, so treat this as the first thing to check if the first deploy fails.)

**Fix, option A (simplest)**: run as root. In the `Dockerfile`, delete the line `USER app`, commit and push.

**Fix, option B (keeps gunicorn unprivileged)**: add an `entrypoint.sh` next to the `Dockerfile`:

```sh
#!/bin/sh
# Disk mounts at runtime owned by root: fix ownership, then drop privileges.
chown app:app /data
exec setpriv --reuid=app --regid=app --init-groups \
  gunicorn app:app -b 0.0.0.0:${PORT:-10000} -w 2 --threads 4 --access-logfile -
```

and change the end of the `Dockerfile` to:

```dockerfile
COPY . .
# (remove: USER app)
CMD ["sh", "/app/entrypoint.sh"]
```

Commit and push, and Render redeploys.

### `sqlite3.OperationalError: database is locked` at startup

**Symptom**: the traceback ends in `app.py line 16 ... db.init(...)` / `PRAGMA journal_mode=WAL`, and the worker exits with code 3.

**Cause**: with two gunicorn workers, both import `app.py` at the same instant and both initialise the empty database. Only one can switch SQLite into WAL mode, and the other fails. It is intermittent and most likely on the very first start.

**Fix**: the `Dockerfile` must start gunicorn with `--preload`, so the app is imported (and the database created) once before the workers fork:

```dockerfile
CMD gunicorn app:app --preload -b 0.0.0.0:${PORT:-10000} -w 2 --threads 4 --access-logfile -
```

Commit and push. Render redeploys. (This is already in the Dockerfile shipped with this guide.)

### `RuntimeError: SECRET_KEY is required in production` (or `DATA_KEY` / `ADMIN_PASSWORD`)

A required variable is missing or empty. Open **Environment**, add it, and save.

### `ValueError: Fernet key must be 32 url-safe base64-encoded bytes`

`DATA_KEY` was not generated with the command in Step 1, or has extra spaces or quotes. Paste the raw key only.

### Deploy stays on "Deploying" and then fails the health check

- Confirm **Health Check Path** is `/healthz`.
- Read the **Logs** for a Python traceback at startup (usually one of the two errors above).
- The container must listen on the `PORT` Render provides. The shipped `Dockerfile` already does (`-b 0.0.0.0:${PORT:-10000}`).

### Everything works but data disappears after a deploy

The service has no disk, or `DB_PATH` points outside the mount path. Check that **Disks** shows `/data` and that `DB_PATH=/data/refuge.db`.

### Login works but you are logged out on the next click

You are on plain `http://` or an unexpected domain. Use the `https://` Render URL or your custom domain. Production cookies are `Secure`. Also check that `SECRET_KEY` has not been changing between deploys (it must be a fixed value).

### `Too many attempts. Wait a minute.` at login

The login limit is 8 attempts per minute per client IP. **On Render the app sits behind Render's proxy and the code does not read `X-Forwarded-For`** (no `ProxyFix` in `app.py`), so every visitor appears to come from the same address. That means the 8-per-minute budget is shared by all staff together. Wait a minute and retry. If several people sign in at once (a shift change, say), fix it by adding to `app.py` after `app = Flask(__name__)`:

```python
from werkzeug.middleware.proxy_fix import ProxyFix
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)
```

### Cache is not used

- The Key Value instance and web service must be in the **same region**.
- Use the **Internal** URL (`redis://red-...`), not the external one.
- The app silently falls back to a per-process cache when Redis is unreachable (see `core/cache.py`), so this problem will not show up as an error.

### Emails stay "queued"

`SMTP_HOST` is unset, or the provider rejected the login. The app stops at the first failure and keeps messages queued. Check the credentials and use **Flush** on **/staff**.

### Build fails on `pip install`

Check the **Logs** for the package named in the error. All dependencies are listed in `requirements.txt`. Re-run **Manual Deploy → Clear build cache & deploy**.

---

## Appendix A: Blueprint alternative

The repository includes a `render.yaml` that creates the same resources in one go.

1. Dashboard → **+ New → Blueprint**.
2. Connect the repository and pick the branch.
3. Render reads `render.yaml`, shows the web service and the Key Value instance, and asks you to fill in the variables marked `sync: false`: `DATA_KEY`, `ADMIN_PASSWORD`, `OUTBOX_TO`, `SMTP_HOST`.
4. Click **Apply**.

Things to check afterwards:
- The Blueprint does not set an instance `plan` for the web service. Confirm in the dashboard that it is a **paid** type, otherwise the disk cannot attach.
- Add the optional SMTP variables manually if you need email.
- The Dockerfile permission issue in Troubleshooting applies equally here.

## Appendix B: Environment variable reference

| Variable | Required in production | Default | Purpose |
|---|---|---|---|
| `APP_ENV` | yes (`production`) | `development` | Strict mode and Secure cookies |
| `SECRET_KEY` | yes | dev value (dev only) | Session signing |
| `DATA_KEY` | yes | dev value (dev only) | Fernet key for field-level encryption |
| `ADMIN_PASSWORD` | yes | dev value (dev only) | Password of the first `admin` user (first start only) |
| `DB_PATH` | yes on Render | `refuge.db` | SQLite file location; must be on the disk |
| `REDIS_URL` | no | empty | Shared cache; falls back to in-process |
| `OUTBOX_TO` | recommended | GitLab incoming address in the code | Recipient of notification emails |
| `SMTP_HOST` | no | empty | Enables sending; empty = messages stay queued |
| `SMTP_PORT` | no | `587` | SMTP port (STARTTLS) |
| `SMTP_USER` / `SMTP_PASS` | no | empty | SMTP login |
| `SMTP_FROM` | no | `noreply@refuge.local` | Sender address |
| `PORT` | set by Render | `10000` | Port gunicorn binds to |
