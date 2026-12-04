#!/usr/bin/env python3
"""One-step installer for Soccer Match Analytics."""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def step(number, text):
    print(f"\n[{number}/4] {text}")


def run(command):
    """Run a command in the project folder; return True if it succeeded."""
    return subprocess.run(command, cwd=ROOT).returncode == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db-user", default="postgres", help="PostgreSQL superuser (default: postgres)")
    parser.add_argument("--skip-db", action="store_true", help="do not run soccer_setup.sql")
    parser.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    args = parser.parse_args()

    if sys.version_info < (3, 9):
        sys.exit("Python 3.9 or newer is required.")

    step(1, "Installing Python packages (requirements.txt)")
    if not run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"]):
        sys.exit("Package installation failed. If pip says the environment is 'externally managed', "
                 "create a virtual environment first:  python -m venv venv  and activate it "
                 "(see README.md), then run this script again.")

    step(2, "Creating the .env settings file")
    env_file = ROOT / ".env"
    if env_file.exists():
        print("  .env already exists - left unchanged.")
    else:
        shutil.copy(ROOT / ".env.example", env_file)
        print("  Created .env (user soccer_app, password soccerapp).")

    step(3, "Creating the database (soccer_setup.sql)")
    if args.skip_db:
        print("  Skipped (--skip-db).")
    elif shutil.which("psql") is None:
        sys.exit("  'psql' was not found on your PATH. Install PostgreSQL (or add its bin folder to "
                 "PATH), then run:  psql -U postgres -f soccer_setup.sql")
    else:
        if not args.yes:
            answer = input("  This DROPS and recreates the database 'soccer_analytics'. Continue? [y/N] ")
            if answer.strip().lower() not in ("y", "yes"):
                sys.exit("  Cancelled. Nothing was changed in the database.")
        print(f"  Running psql as user '{args.db_user}' - enter that user's password if asked.")
        if not run(["psql", "-U", args.db_user, "-f", "soccer_setup.sql"]):
            sys.exit("  soccer_setup.sql failed. Read the error above (wrong password? "
                     "is the database in use by another program?).")

    step(4, "Checking the connection")
    if not run([sys.executable, "check_setup.py"]):
        sys.exit("  The connection check failed. Check DB_PASSWORD etc. in .env, then run: "
                 "python check_setup.py")
    print("\nAll done. Start the application with:  python main.py")


if __name__ == "__main__":
    main()
