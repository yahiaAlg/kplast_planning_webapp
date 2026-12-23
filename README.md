# Découpe: cutting-phase planning (Django backend)

Bootstrap, Boxicons, GSAP and Chart.js are bundled in `core/static/vendor/`; only the Google fonts
need internet access.

## Requirements
Python 3.10+. Development uses SQLite; production needs PostgreSQL 15+ (UTF-8).

## Development setup (SQLite)
Linux or macOS:
```bash
python3 -m venv .venv && . .venv/bin/activate
cp env.example .env
./build.sh
```
Windows, PowerShell (in Command Prompt use `.venv\Scripts\activate.bat`):
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
copy env.example .env
.\build.bat
```
Then, on any system:
```
python manage.py createsuperuser    # gets the Administrator role
python manage.py runserver          # http://127.0.0.1:8000/
```
`.env` is loaded automatically; real environment variables take precedence over it.
To develop against PostgreSQL instead, also set `DB_ENGINE=postgresql` and the `DB_*` variables.

## Environment variables
| Variable | Default | Use |
|---|---|---|
| `DJANGO_DEBUG` | `0` | `1` for development only |
| `DJANGO_SECRET_KEY` | none | required when debug is off |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | comma-separated host names |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | empty | e.g. `https://cutting.example.local` |
| `DJANGO_HTTPS` | `1` | `0`: plain HTTP (trial on a closed network only) |
| `DJANGO_BEHIND_PROXY` | `0` | `1` when a reverse proxy terminates TLS |
| `DJANGO_HSTS_SECONDS` | `3600` | raise once HTTPS is stable |
| `DJANGO_LOG_LEVEL` | `ERROR` | console log level |
| `DB_ENGINE` | empty | `postgresql`: use PostgreSQL in dev mode too |
| `DJANGO_MEDIA_ROOT` | `media/` | folder for uploaded files |
| `DATABASE_URL` | empty | `postgresql://…`; overrides the `DB_*` variables |
| `SQLITE_PATH` | `db.sqlite3` | dev database file |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | `cutting`, `cutting`, empty, `localhost`, `5432` | database |

## Production
```bash
export DJANGO_SECRET_KEY=... DJANGO_ALLOWED_HOSTS=cutting.example.local DJANGO_BEHIND_PROXY=1
./build.sh                 # Windows: .\build.bat
python manage.py check --deploy
```
- Run `config.wsgi:application` with any WSGI server, behind a reverse proxy with HTTPS.
- WhiteNoise serves `/static/` from `staticfiles/`; the proxy may serve it instead. It must **not** serve `media/`: drawings and
  the logo are only available to signed-in users, through the application.
- The proxy must set `X-Forwarded-Proto` and overwrite any value sent by the client.
- `check --deploy` leaves two HSTS warnings (subdomains, preload) on purpose.

## Deploy on Render
`render.yaml` creates a web service, a PostgreSQL 16 database and a 1 GB disk for uploads, in
Frankfurt. All three are **paid**; check current prices before applying.

1. Push this folder as the root of a GitHub or GitLab repository.
2. In Render: New → Blueprint → choose the repository.
3. When asked, enter the first administrator's name, password and email.
4. After the first sign-in, delete `DJANGO_SUPERUSER_PASSWORD` from the service's environment.

- The build installs dependencies and collects static files. Migrations and first seeding run at
  start (`build.py release`), because the disk is not available during the build.
- A custom domain must be added to `DJANGO_ALLOWED_HOSTS` and, with `https://`, to
  `DJANGO_CSRF_TRUSTED_ORIGINS`.
- A service with a disk runs one instance and has a short interruption on each deploy.
- The database accepts private connections only; to run `pg_dump` from outside, add your IP
  address in its access control. Back up the disk (`/var/data/media`) with it.

## First use (in the admin)
1. Create users and give each a role (requirements §6). "Staff status" only opens the admin;
   rights come from the role.
2. Fill in the company information (identity, TVA, fiscal and legal data).
3. Review the open items of the validation register.

## Backup and restore (NFR-07)
Back up the database and `media/` together, every day:
```bash
pg_dump -Fc -h localhost -U cutting cutting > cutting_$(date +%F).dump
tar czf media_$(date +%F).tar.gz media
```
Test a restore into a spare database:
```bash
createdb -U cutting -h localhost -T template0 -E UTF8 cutting_restore
pg_restore -h localhost -U cutting -d cutting_restore --exit-on-error cutting_YYYY-MM-DD.dump
DB_NAME=cutting_restore python manage.py check && DB_NAME=cutting_restore python manage.py showmigrations
```

## Tests
```bash
export DJANGO_DEBUG=1 DB_PASSWORD=change-me
python manage.py test
python -m unittest engine.tests.test_layouts engine.tests.test_plan
```

Type check (development only): `pip install mypy django-stubs`, then
`mypy .`.

## Acceptance cases (requirements §16)
| Cases | Where |
|---|---|
| TC-01 to TC-14 | `engine/tests/` |
| TC-20 to TC-22 | `engine/tests/test_plan.py`, `cutting/tests/test_services.py` |
| TC-23, TC-24, TC-30, TC-41, TC-45, TC-53 | `cutting/tests/test_acceptance.py` |
| TC-34 | `engine/tests/test_plan.py` |
| TC-40, TC-42 to TC-44 | `cutting/tests/test_services.py`, `test_outputs.py` |
| TC-50 to TC-54 | `estimation/tests/`, `refdata/tests/test_seed.py` |
| **TC-31, TC-32, TC-33, TC-46** | **not testable yet: they need the templates and JavaScript** |
