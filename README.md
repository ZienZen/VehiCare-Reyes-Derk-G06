# VehiCare

Full-stack Django app (templates frontend) with PostgreSQL on Supabase.

## Features
- Account registration with validation (required fields, valid and unique email, unique username, matching passwords, hashed passwords)
- Login / logout with clear messages; `@login_required` protection
- Role-based dashboards (Admin and Vehicle Owner); users cannot open the other role's dashboard by URL
- User profile (view and edit own name, email, contact number, photo)
- **Core feature: Vehicle Management.** Vehicle Owners add, view, search, edit, and delete their own cars and motorcycles (stored in PostgreSQL/Supabase, each linked to its owner by ForeignKey). Admins get a read-only overview of all vehicles.
- Public landing page and black-and-gold themed interface (Django templates)

## Setup (Windows PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
1. Open `.env` and replace `DB_PASSWORD` with your Supabase database password.
2. Run:
```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
Superusers automatically get the **Admin** role. Everyone who registers through the site is a **Vehicle Owner**.

## Run the automated tests
```powershell
python manage.py test
```
Run one app at a time with `python manage.py test vehicles`, `python manage.py test maintenance`, or `python manage.py test accounts`.

- The suite has 45 tests: Vehicle Management and Maintenance/Reminders (valid input, invalid input, login required, blocked access to another user's record, POST-only deletes, CSRF), plus the registration, login, dashboard, and profile features.
- Django creates a temporary `test_<DB_NAME>` database on your Supabase server and removes it afterwards, so the database user needs permission to create databases. Your real data is not touched.

## Hardening notes (Project Development 3)
- `DEBUG` is read from `.env` and is `False` when missing. Keep `DEBUG=False` to see the custom 404, 403, and 500 pages. With `DEBUG=False`, Django does not serve uploaded profile photos locally.
- Copy `.env.example` to `.env` and fill in your own values. `.env` is ignored by git; never commit it.
- Every core-feature view requires login and a role check, fetches records by owner (`get_object_or_404`), and changes data only through POST with a CSRF token.
- Lists are paginated (10 per page).

## Deployment (Project Development 4)
**Deployment link:** `https://<your-service-name>.onrender.com`  <!-- replace after deploying -->

**Test accounts** (test passwords only; created by `python manage.py seed_demo`)

| Role | Username | Password |
|---|---|---|
| Admin | `demo_admin` | `VehiCare-Demo-2026` |
| Vehicle Owner | `demo_owner` | `VehiCare-Demo-2026` |

**Deployment steps followed** (Render + Supabase PostgreSQL)
1. Pushed the `deploy/production-settings` branch, merged it into `develop`, then merged `develop` into `main`.
2. Render dashboard: **New + > Blueprint** (or **Web Service**), connect this repository, branch `main`. `render.yaml` supplies the settings below.
3. Build command `./build.sh` (installs packages, runs `collectstatic`, applies migrations to the Supabase database). Start command `gunicorn vehicare.wsgi:application`.
4. Environment variables set in Render (never in code): `SECRET_KEY`, `DEBUG=False`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `SECURE_COOKIES=True`, `SECURE_SSL_REDIRECT=True`. `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` already include the Render domain through `RENDER_EXTERNAL_HOSTNAME`; add a custom domain with `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` if you use one.
5. After the first deploy, opened **Shell** in Render (or ran locally against the same database) and ran `python manage.py seed_demo` to create the test accounts and sample data.
6. Opened the site over HTTPS and checked: login for both roles, vehicles and maintenance pages, a bad URL showing the custom 404 page, and that styles load.

Notes: static files are served by WhiteNoise. Uploaded profile photos are stored on the server disk, which Render's free plan resets on each deploy (known limitation, ISS-02). Free web services sleep after inactivity, so the first request can take about a minute.

