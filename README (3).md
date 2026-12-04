# Soccer Match Analytics Database

A PostgreSQL database for soccer match data with a Python
command-line application. Course project for File Structures, by Liam Goodger.

The 12 clubs (Premier League and La Liga) are real. All players, managers, match
results and statistics are randomly generated sample data and are not real.

## Requirements

| Item | Version |
|---|---|
| Operating system | Windows 10/11, macOS or Linux |
| PostgreSQL | 14 or newer (includes the `psql` command-line tool) |
| Python | 3.9 or newer |
| Python packages | `psycopg2-binary`, `pandas`, `python-dotenv` (listed in `requirements.txt`) |

## Installation

### Quick way
1. Install PostgreSQL and Python (see below if you do not have them).
2. In this folder run: `python install.py`
   It installs the packages, creates `.env`, builds the database with `psql`
   (asks for the PostgreSQL superuser password) and checks the connection.
3. Start the program: `python main.py`

### Manual way
1. **Install PostgreSQL** from https://www.postgresql.org/download/ (remember the
   password you choose for the `postgres` user). Make sure `psql` works in a terminal.
2. **Create the database** (user, database, tables, triggers and sample data in one go):

       psql -U postgres -f soccer_setup.sql

   This creates the database user `soccer_app` (password `soccerapp`) and the
   database `soccer_analytics`. It drops and recreates that database, so it is safe to
   re-run. Use `psql`, not a graphical tool: the script uses `psql` commands.
3. **Set up Python** (a virtual environment is recommended):

       python -m venv venv
       source venv/bin/activate          # Windows: venv\Scripts\activate
       pip install -r requirements.txt

4. **Create the settings file:** copy `.env.example` to `.env`
   (Windows: `copy .env.example .env`). Change `DB_PASSWORD` only if you changed the
   password in `soccer_setup.sql`.
5. **Check:** `python check_setup.py` should print "Connected successfully!".
6. **Run:** `python main.py`

## Using the program

`python main.py` shows a numbered menu. Type a number and follow the prompts.
In any ID prompt, type `?` to see a list of valid IDs. `Ctrl+C` cancels the current
function. A full walkthrough with screenshots is in the user manual (report).

| # | Function | What it does |
|---|---|---|
| 1 | Add a match | Creates a 0-0 match and empty stats rows for both teams |
| 2 | Add a player to a lineup | Starter or bench, with position and shirt number |
| 3 | Add a goal | Records the goal and updates the score (own goals credit the other team) |
| 4 | Add a substitution | Same team, starter/bench rules, max 5 per team |
| 5 | Record a player's stats | Cards plus goalkeeper stats or shots, depending on position |
| 6 | Update a team's match stats | Possession, shots, shots on target, corners, xG |
| 7 | Update a match's date / venue | The date must stay inside the season |
| 8 | Transfer a player | Closes the current contract, opens a new one |
| 9 | Delete a goal | Fixes the score and renumbers later goals |
| 10 | Delete a match | Also deletes lineups, goals, subs and stats |
| 11 | Search matches | By team, dates, league, season (all optional) |
| 12 | Match detail | Stats, lineups, goals and substitutions on one screen |
| 13 | Search players | By name, position, team, league; can open function 15 |
| 14 | Team season summary | Record, points, rank, averages, match list |
| 15 | Player stats summary | Appearances, minutes, goals, assists, goals per 90, shot conversion |
| 16 | Compare two teams | Side-by-side record and statistics for a period |
| 17 | Possession / xG vs outcome | Matches where the team with more possession or xG lost |

## Project layout

    soccer_setup.sql   one script: user, database, tables, triggers, sample data
    main.py            menu (entry point)
    matches.py         functions 1, 3, 4, 7, 9, 10, 11, 12
    players.py         functions 2, 5, 8, 13, 15
    stats.py           functions 6, 14, 16, 17
    db.py              connection, transactions, ValidationError
    ui.py              prompts and table printing
    lookup.py          the "?" ID lists
    check_setup.py     connection test
    install.py         optional one-step installer
    .env.example       database settings template

