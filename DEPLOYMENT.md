# Deploying Index for free

Index is a Flask app with SQLite locally and PostgreSQL in production. This guide
uses **only free services**:

| Service | What it does | Cost |
| --- | --- | --- |
| GitHub | Stores the source code | Free |
| Render Web Service (Free instance) | Runs the Flask app | Free |
| Neon Postgres (Free plan) | Stores accounts, courses, tasks, notes, quizzes and study data | Free |

Nothing in this guide requires a paid Render plan, a Render disk, or a credit
card. If Render shows **$7/month** or asks you to choose **Starter**, stop: the
Free instance type has not been selected.

## Why the database is not on Render

Render's free PostgreSQL databases **expire 30 days after creation**. After that
they stop working unless you upgrade to a paid database. That is not suitable for
student accounts and coursework.

Render's free web service also has **no persistent disk**. A SQLite file inside
the app would be deleted on every deploy or restart.

For those reasons, production uses **Neon Postgres**, which has a free plan with
no time limit. Neon's free plan currently includes about **1 GB of storage** and
a monthly compute allowance, and its compute can scale to zero when idle. Check
Neon's pricing page for current limits before relying on it long-term.

## Free-tier limitations

- The Render service **spins down after inactivity**. The first visit afterwards
  can take 30–60 seconds.
- The free instance has **0.1 CPU and 512 MB RAM**. Index is lightweight, but
  heavy simultaneous use will be slow.
- **Database data persists** in Neon across deploys and restarts.
- **Uploaded course files do not persist** on free Render because there is no
  disk. Use link resources for important materials, or add free object storage
  later. Links stored in the database are safe.
- Render free services have monthly usage limits. If they are exceeded, the
  service may be suspended until the next month.

## Files used by Render

- `wsgi.py` — the app entry point used by gunicorn.
- `requirements.txt` — Python dependencies, including the Postgres driver.
- `render.yaml` — optional Blueprint using the free plan and no disk.
- `/healthz` — health-check endpoint.
- `.python-version` — pins Python 3.12.5.

## Step 1 — Back up the local database

Your existing data stays on your Mac. Make a backup before doing anything else:

```bash
cd "/Users/darigne/Documents/Default Project"
cp instance/studysync.db instance/studysync-backup.db
```

The local SQLite database is ignored by Git and is never uploaded to GitHub.

The live site starts with a new, empty Neon database. If you later want to copy
your existing accounts and records into production, that is a separate migration
step. Do not delete the local database.

## Step 2 — Create the free Neon database

1. Go to <https://neon.com> and create a free account. No credit card is needed
   for the Free plan.
2. Create a project named `index`.
3. Choose a region close to your Render region, for example **AWS us-west-2
   (Oregon)** if Render is in Oregon.
4. Open **Connection Details** and copy the connection string. It looks like:

   ```text
   postgresql://USER:PASSWORD@ep-xxxx-pooler.us-west-2.aws.neon.tech/neondb?sslmode=require
   ```

5. Keep this string secret. It is the database password. Do not commit it to
   GitHub, paste it in a screenshot, or put it in `config.py`.

The app reads it from the `DATABASE_URL` environment variable.

## Step 3 — Create the free Render web service

1. Sign in at <https://dashboard.render.com>.
2. Click **New → Web Service**.
3. Connect your GitHub account if prompted and select the repository that
   contains Index.
4. Fill in the form:

| Field | Value |
| --- | --- |
| Name | `index-study` (or any name) |
| Region | Oregon (or the region closest to you) |
| Branch | `main` |
| Root Directory | leave blank |
| Runtime | `Python 3` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 120` |
| Instance Type | **Free** |

5. Under **Advanced**, set the health check path to:

   ```text
   /healthz
   ```

6. Add these environment variables:

| Key | Value |
| --- | --- |
| `PYTHON_VERSION` | `3.12.5` |
| `SECRET_KEY` | click **Generate** |
| `DATABASE_URL` | the Neon connection string from Step 2 |
| `SESSION_COOKIE_SECURE` | `1` |

Do **not** add `UPLOAD_FOLDER` pointing at `/var/data`, and do **not** add a
Render disk. Free services cannot attach persistent disks.

7. Confirm the summary says **Free** and **$0/month**. If it says Starter or
   $7/month, go back and change the instance type.
8. Click **Deploy web service**.

### Optional: Blueprint instead of the manual form

The repository contains `render.yaml`, which is already set to:

- `plan: free`
- no disk
- the correct build and start commands
- a generated `SECRET_KEY`
- a `DATABASE_URL` you enter during setup

Use **New → Blueprint**, select the repository, and paste the Neon connection
string when Render asks for `DATABASE_URL`. Still confirm the plan is Free before
applying it.

## Step 4 — Check the deploy logs

Open the service → **Logs**. A successful deploy shows lines similar to:

```text
Starting gunicorn
Listening at: http://0.0.0.0:...
Booting worker
```

The first startup also runs `db.create_all()`, which creates the Postgres tables.

Common errors:

| Error | Cause | Fix |
| --- | --- | --- |
| `ModuleNotFoundError: No module named 'wsgi'` | Wrong start command or root directory | Use `gunicorn wsgi:app ...` and leave Root Directory blank |
| `could not connect to server` | Wrong `DATABASE_URL` | Re-copy the Neon connection string |
| `permission denied for schema public` | Neon role/permission issue | Use the connection string Neon provided for the project owner |
| `PermissionError: /var/data` | Paid disk paths used on free | Remove `UPLOAD_FOLDER` and any `/var/data` values |
| Health check failed | App did not bind to `$PORT` | Use the full start command above |

## Step 5 — Verify the live site

1. Open:

   ```text
   https://YOUR-SERVICE.onrender.com/healthz
   ```

   It should return:

   ```json
   {"status":"ok"}
   ```

2. Open the site root and register a new account.
3. Create a course, task, flashcard and quiz.
4. Log out, log back in, and confirm the records are still there.
5. Redeploy from Render and confirm the records are still there. This proves the
   data is in Neon rather than the temporary Render filesystem.

## Step 6 — Future updates

After changing the project locally:

```bash
cd "/Users/darigne/Documents/Default Project"
PYTHONPATH=. ./venv/bin/pytest
git add .
git commit -m "Describe the change"
git push
```

Render watches the connected branch. When `main` changes, it redeploys
automatically. To redeploy manually, open the service and choose
**Manual Deploy → Deploy latest commit**.

## Security checklist

- `SECRET_KEY` is generated by Render, not stored in Git.
- `DATABASE_URL` is entered only in Render's environment settings.
- `instance/`, `*.db`, `.env` and `.env.*` are ignored by Git.
- Passwords are hashed by the app; plain-text passwords are never stored.
- Session cookies use `HttpOnly`, `SameSite=Lax` and `Secure` in production.
