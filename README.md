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

