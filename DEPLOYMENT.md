# Deploying Index on Render

Index is a Flask app backed by SQLite and local file uploads. On Render, both
the database and the uploads folder must live on a persistent disk so accounts,
study history and course materials survive restarts and redeploys.

## What is in this repository

- `render.yaml` — a Render Blueprint for the web service and its disk.
- `wsgi.py` — the gunicorn entry point.
- `config.py` — reads `DATABASE_URL`, `UPLOAD_FOLDER`, `SECRET_KEY` and
  `SESSION_COOKIE_SECURE` from environment variables.
- `/healthz` — a lightweight health check used by Render.

## Important plan requirement

Render persistent disks are **not available on the free web-service plan**.
The Blueprint uses the paid `starter` plan. If you deploy on a free instance,
the service starts but the disk cannot be attached and the database would be
lost on every deploy/restart, which breaks the requirement to preserve data.

## Option A — Blueprint (recommended)

1. Push this repository to GitHub/GitLab.
2. In the Render dashboard choose **New → Blueprint**.
3. Select the repository. Render reads `render.yaml`.
4. Apply the Blueprint. Render creates:
   - web service `index-study`
   - disk `index-data` mounted at `/var/data`
   - `SECRET_KEY` generated automatically
   - `DATABASE_URL=sqlite:////var/data/studysync.db`
   - `UPLOAD_FOLDER=/var/data/uploads`
   - `SESSION_COOKIE_SECURE=1`
5. Wait for the first deploy to finish, then open the service URL.

## Option B — manual web service

Use these exact settings if you prefer the dashboard:

| Setting | Value |
| --- | --- |
| Environment | Python |
| Build command | `pip install -r requirements.txt` |
| Start command | `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 120` |
| Health check path | `/healthz` |
| Plan | Starter (or any plan that supports disks) |

Environment variables:

| Key | Value |
| --- | --- |
| `PYTHON_VERSION` | `3.12.5` |
| `SECRET_KEY` | click **Generate** (never commit a real key) |
| `DATABASE_URL` | `sqlite:////var/data/studysync.db` |
| `UPLOAD_FOLDER` | `/var/data/uploads` |
| `SESSION_COOKIE_SECURE` | `1` |

Persistent disk:

| Setting | Value |
| --- | --- |
| Name | `index-data` |
| Mount path | `/var/data` |
| Size | 1 GB (enough for this app) |

Do not set a relative SQLite path such as `sqlite:///studysync.db` in
production: it resolves inside the ephemeral app directory and is wiped on
deploy.

## Migrating your existing database

The schema upgrade runs automatically on start (`app/schema.py`), so an older
copy of `instance/studysync.db` is upgraded in place. Transfer the existing
database before the first real use so accounts and records are preserved.

### Transfer with an SQL dump (works in the Render Shell)

On your computer:

```bash
cd "/Users/darigne/Documents/Default Project"
sqlite3 instance/studysync.db .dump | gzip -9 | base64 > /tmp/index-db.b64
wc -c /tmp/index-db.b64
```

Open the Render service → **Shell**, then create the file from the base64 text.
If the file is small you can paste it with a heredoc:

```bash
mkdir -p /var/data
base64 -d > /tmp/index-db.gz <<'EOF'
PASTE_THE_BASE64_TEXT_HERE
EOF
```

Then replace the live database and restart the service:

```bash
gzip -dc /tmp/index-db.gz > /var/data/studysync.db
ls -lh /var/data/studysync.db
```

Use the dashboard **Manual Deploy → Restart service** (or redeploy) after the
file is in place. Starting from an SQL dump also recreates indexes and avoids
SQLite journal/WAL files from the old machine.

> The app also creates empty tables on first start if no database exists. In
> that case you can register accounts fresh, but the original records are not
> carried over automatically.

### Transfer uploaded course files

From the project directory:

```bash
tar -czf /tmp/index-uploads.tgz -C instance uploads
base64 < /tmp/index-uploads.tgz > /tmp/index-uploads.b64
```

Then in the Render Shell:

```bash
mkdir -p /var/data
base64 -d > /tmp/index-uploads.tgz <<'EOF'
PASTE_THE_BASE64_TEXT_HERE
EOF
tar -xzf /tmp/index-uploads.tgz -C /var/data
```

This recreates `/var/data/uploads`. File resources in the database reference
their stored names, so keep the folder structure.

## Verify the deployment

1. Open `https://<your-service>.onrender.com/healthz` and confirm
   `{"status":"ok"}`.
2. Log in with an existing account (if you migrated the database) or register
   a new one.
3. Create a course, a task and a class meeting; reload the page.
4. Restart the service from the Render dashboard and confirm the records are
   still present.
5. Upload a resource, restart, and download it again to confirm the disk is
   persistent.

## Security notes

- `SECRET_KEY` comes from Render and is not stored in the repository.
- `SESSION_COOKIE_SECURE=1` requires HTTPS, which Render provides.
- CSRF protection is enabled for every form and for the JSON chart-preference
  request.
- Keep the disk to a single gunicorn worker (`--workers 1`, multiple threads).
  SQLite allows only one writer at a time; one worker avoids lock contention.
