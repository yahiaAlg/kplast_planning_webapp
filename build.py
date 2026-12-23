"""Build on Windows, Linux or macOS: dependencies, static files, schema, initial data.

    build.sh (Linux, macOS)   or   build.bat (Windows)

"build.py release" only migrates, seeds and creates the administrator (used when a host
starts the server). Safe to run again. Settings come from the environment or .env (see env.example): DJANGO_DEBUG=1
for development (SQLite); for production DJANGO_SECRET_KEY and DB_*. Optional first administrator: DJANGO_SUPERUSER_USERNAME,
DJANGO_SUPERUSER_PASSWORD, DJANGO_SUPERUSER_EMAIL.
"""
import importlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(*args: str, capture: bool = False) -> str:
    """Run this interpreter; any failure stops the build."""
    env = {**os.environ, "PYTHONUTF8": "1"}  # same text encoding on every system
    done = subprocess.run([sys.executable, *args], cwd=ROOT, env=env, check=True,
                          stdout=subprocess.PIPE if capture else None, encoding="utf-8")
    return (done.stdout or "").strip()


def ask(code: str) -> bool:
    return run("manage.py", "shell", "-v", "0", "-c", code, capture=True) == "1"


def main(release_only: bool = False) -> None:
    if not release_only:
        run("-m", "pip", "install", "-r", "requirements.txt")
        importlib.invalidate_caches()  # python-dotenv may have just been installed
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
    if not release_only:
        run("manage.py", "collectstatic", "--noinput")
    run("manage.py", "migrate", "--noinput")

    # seed_data refuses a database that already has data, so ask first.
    if ask("from refdata.models import CatalogueVersion as C; print(int(not C.objects.exists()))"):
        run("manage.py", "seed_data")

    username = os.environ.get("DJANGO_SUPERUSER_USERNAME")
    if username and ask("import os; from django.contrib.auth.models import User as U; "
                        "print(int(not U.objects.filter("
                        "username=os.environ['DJANGO_SUPERUSER_USERNAME']).exists()))"):
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL") or "admin@localhost.localdomain"
        run("manage.py", "createsuperuser", "--noinput", "--username", username, "--email", email)
    print("Build finished.")


if __name__ == "__main__":
    try:
        main(release_only="release" in sys.argv[1:])
    except subprocess.CalledProcessError as error:
        sys.exit(f"Build failed (exit code {error.returncode}). See the messages above.")
