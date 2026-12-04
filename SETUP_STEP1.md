# Step 1: Environment setup (PostgreSQL + Python)

## 1. Install PostgreSQL
- Windows/Mac: installer from https://www.postgresql.org/download/ (keep port 5432, remember the postgres password)
- Ubuntu: `sudo apt install postgresql postgresql-contrib`
- Mac (Homebrew): `brew install postgresql@16 && brew services start postgresql@16`

## 2. Create the database and app user
Open psql (`psql -U postgres`) and run:

    CREATE USER soccer_app WITH PASSWORD 'change_me';
    CREATE DATABASE soccer_analytics OWNER soccer_app;

(In Step 2 these lines move into your single .sql file.)

## 3. Python environment
    python -m venv venv
    source venv/bin/activate        # Windows: venv\Scripts\activate
    pip install -r requirements.txt

## 4. Configure credentials
    cp .env.example .env            # then edit the password if you changed it

## 5. Verify
    python check_setup.py
Expected: "Connected successfully!" followed by your Postgres version.

## Planned layout
    soccer_db/
      sql/schema.sql      (Step 2-4: tables + data)
      db.py               (connection)
      matches.py          (functions 1-4, 7, 9-12)
      players.py          (functions 2, 5, 8, 13, 15)
      stats.py            (functions 6, 14, 16, 17)
      main.py             (menu)
      requirements.txt
      README.md
