#!/usr/bin/env python3
"""Generate sql/03_sample_data.sql for the Soccer Match Analytics database.

Usage (from the project root or from this folder):
    python data_generator/generate_data.py

Real clubs (see config.py) + fictional players, managers, results and stats.
Output is deterministic (fixed SEED), so re-running gives the same file.

The data is built to satisfy every rule in 01_schema.sql and 02_triggers.sql:
  * Match score == goals credited to each side (own goals count for the opponent)
  * Goal scorers / assisters are in the match lineup AND on the pitch at that minute
  * Substitutions are same-team, starter out / bench player in
  * Stats rows only exist for players who actually played
Insert order matches the trigger requirements:
  League -> Season -> Team -> Competes_In -> Match -> Lineup -> Goal/Sub/Stats
"""
import math
import random
from datetime import date, timedelta
from pathlib import Path

from config import LEAGUES, NAMES, TEAMS

SEED = 2026
OUT_FILE = Path(__file__).resolve().parent.parent / "sql" / "03_sample_data.sql"
SEQUENCE_MARKER = "-- ==== SEQUENCE RESET (PostgreSQL only) ===="

rng = random.Random(SEED)

# Squad layout per team: position -> shirt numbers (index = depth-chart order)
SQUAD_LAYOUT = [
    ("GK", [1, 13]),
    ("DF", [2, 3, 4, 5, 15]),
    ("MF", [6, 8, 10, 14, 16]),
    ("FW", [7, 9, 11, 17]),
]
STARTERS_PER_POS = {"GK": 1, "DF": 4, "MF": 4, "FW": 2}          # 4-4-2
DEPTH_WEIGHTS = [5.0, 3.5, 2.5, 1.8, 1.0]                         # favour first-choice players
SCORER_WEIGHT = {"FW": 6, "MF": 3, "DF": 1}
ASSIST_WEIGHT = {"FW": 2, "MF": 3, "DF": 1}
SHOT_WEIGHT = {"FW": 5.0, "MF": 2.5, "DF": 0.8}


# ---------------------------------------------------------------- helpers
def q(value):
    """Format a Python value as a SQL literal."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        return f"{value:.2f}"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, date):
        return f"'{value.isoformat()}'"
    return "'" + str(value).replace("'", "''") + "'"


def poisson(lam):
    """Knuth's Poisson sampler (stdlib only)."""
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def random_date(lo, hi):
    return lo + timedelta(days=rng.randint(0, (hi - lo).days))


def add_years(d, years):
    try:
        return d.replace(year=d.year + years)
    except ValueError:                      # Feb 29
        return d.replace(year=d.year + years, day=28)


def weighted_pick(items, weights):
    return rng.choices(items, weights=weights, k=1)[0]


def weighted_sample(items, k, weights):
    """Weighted sample without replacement (Efraimidis-Spirakis)."""
    keyed = sorted(items, key=lambda it: rng.random() ** (1.0 / weights(it)), reverse=True)
    return keyed[:k]


# ---------------------------------------------------------------- people
people, nationalities, players_tbl, positions_tbl, coaches_tbl = [], [], [], [], []
used_names = set()
next_person_id = 1


def new_person(nats, born_lo, born_hi):
    """Create a Person (+ nationalities); returns (id, birth_date)."""
    global next_person_id
    firsts, lasts = NAMES[nats[0]]
    while True:
        first, last = rng.choice(firsts), rng.choice(lasts)
        if (first, last) not in used_names:
            used_names.add((first, last))
            break
    pid, next_person_id = next_person_id, next_person_id + 1
    born = random_date(born_lo, born_hi)
    people.append((pid, first, last, born))
    for n in nats:
        nationalities.append((pid, n))
    return pid, born


def pick_nationalities(home_nation):
    first = home_nation if rng.random() < 0.45 else rng.choice(list(NAMES))
    nats = [first]
    if rng.random() < 0.10:                 # some dual nationals
        second = rng.choice([n for n in NAMES if n != first])
        nats.append(second)
    return nats


# ---------------------------------------------------------------- build clubs
league_by_id = {L["id"]: L for L in LEAGUES}
teams = []                                   # dicts
plays_for, manages = [], []

# Coaches first so they get the lowest IDs
for idx, t in enumerate(TEAMS, start=1):
    team = {**t, "id": idx, "squad": []}
    teams.append(team)
team_by_id = {t["id"]: t for t in teams}

for team in teams:
    home_nation = league_by_id[team["league"]]["country"]
    cur_start = random_date(date(2021, 7, 1), date(2024, 6, 30))
    # current manager
    cid, _ = new_person(pick_nationalities(home_nation), date(1963, 1, 1), date(1982, 12, 31))
    coaches_tbl.append((cid, rng.choice(["UEFA Pro", "UEFA Pro", "UEFA Pro", "UEFA A"])))
    manages.append((cid, team["id"], cur_start, None))
    # former manager
    fid, _ = new_person(pick_nationalities(home_nation), date(1955, 1, 1), date(1975, 12, 31))
    coaches_tbl.append((fid, rng.choice(["UEFA Pro", "UEFA A"])))
    manages.append((fid, team["id"], date(2017, 7, 1), cur_start - timedelta(days=1)))

# Players
for team in teams:
    home_nation = league_by_id[team["league"]]["country"]
    for pos, shirts in SQUAD_LAYOUT:
        for depth, shirt in enumerate(shirts):
            pid, born = new_person(pick_nationalities(home_nation), date(1990, 1, 1), date(2005, 12, 31))
            foot = weighted_pick(["Right", "Left", "Both"], [65, 25, 10])
            players_tbl.append((pid, foot))
            positions_tbl.append((pid, pos))
            if pos != "GK" and rng.random() < 0.20:
                second = {"DF": "MF", "FW": "MF"}.get(pos) or rng.choice(["DF", "FW"])
                positions_tbl.append((pid, second))
            team["squad"].append({"id": pid, "team": team["id"], "pos": pos,
                                  "depth": depth, "shirt": shirt, "born": born})
            # current contract
            start = max(random_date(date(2019, 7, 1), date(2024, 7, 1)), add_years(born, 17))
            plays_for.append((pid, team["id"], start, None))
            # ~15% have a previous club
            if rng.random() < 0.15 and (start - add_years(born, 17)).days > 400:
                prev_start = random_date(add_years(born, 17), start - timedelta(days=365))
                prev_team = rng.choice([t for t in teams if t["id"] != team["id"]])
                plays_for.append((pid, prev_team["id"], prev_start, start - timedelta(days=1)))

# ---------------------------------------------------------------- fixtures
def round_robin(ids):
    ids = list(ids) + ([None] if len(ids) % 2 else [])
    n, rounds = len(ids), []
    for _ in range(n - 1):
        rounds.append([(ids[i], ids[n - 1 - i]) for i in range(n // 2)
                       if ids[i] is not None and ids[n - 1 - i] is not None])
        ids = [ids[0]] + [ids[-1]] + ids[1:-1]
    return rounds


fixtures = []                                # dicts, simulated below
for L in LEAGUES:
    league_teams = [t["id"] for t in teams if t["league"] == L["id"]]
    for label, s, e in L["seasons"]:
        s, e = date.fromisoformat(s), date.fromisoformat(e)
        rounds = round_robin(league_teams)
        if L["format"] == "double":
            rounds = rounds + [[(b, a) for a, b in r] for r in rounds]
        else:
            rounds = [[(a, b) if rng.random() < 0.5 else (b, a) for a, b in r] for r in rounds]
        first_sat = s + timedelta(days=(5 - s.weekday()) % 7)
        spacing = max(7, ((e - first_sat).days // len(rounds)) // 7 * 7)
        for i, r in enumerate(rounds):
            base = first_sat + timedelta(days=spacing * i)
            for home, away in r:
                d = base + timedelta(days=1 if rng.random() < 0.35 else 0)
                assert d <= e, "match date outside season"
                fixtures.append({"league": L["id"], "season": label, "home": home,
                                 "away": away, "date": d})

fixtures.sort(key=lambda f: (f["date"], f["league"], f["home"]))
for i, f in enumerate(fixtures, start=1):
    f["id"] = i


# ---------------------------------------------------------------- simulate
def build_side(team):
    """Pick starters, bench and substitutions for one team in one match."""
    squad = team["squad"]
    starters, bench = [], []
    for pos, _ in SQUAD_LAYOUT:
        group = [p for p in squad if p["pos"] == pos]
        chosen = weighted_sample(group, STARTERS_PER_POS[pos],
                                 lambda p: DEPTH_WEIGHTS[p["depth"]])
        starters += chosen
        bench += [p for p in group if p not in chosen]
    out_pool = [p for p in starters if p["pos"] != "GK"]
    in_pool = [p for p in bench if p["pos"] != "GK"]
    n_subs = rng.choice([2, 3, 3, 4, 4])
    minutes = sorted(rng.sample(range(46, 87), n_subs))
    outs = rng.sample(out_pool, n_subs)
    ins = rng.sample(in_pool, n_subs)
    subs = [{"minute": m, "out": o, "in": i} for m, o, i in zip(minutes, outs, ins)]
    return {"team": team, "starters": starters, "bench": bench, "subs": subs}


def on_pitch(side, minute):
    """Players on the pitch at `minute` (sub minute: incoming player is on)."""
    players = list(side["starters"])
    for s in side["subs"]:
        if minute >= s["minute"]:
            players.remove(s["out"])
            players.append(s["in"])
    return players


def simulate(f):
    th, ta = team_by_id[f["home"]], team_by_id[f["away"]]
    ratio = th["strength"] / ta["strength"]
    goals_h = poisson(clamp(1.45 * ratio ** 0.8, 0.4, 3.3))
    goals_a = poisson(clamp(1.15 * (1 / ratio) ** 0.8, 0.3, 3.0))
    sides = {"H": build_side(th), "A": build_side(ta)}
    opp = {"H": "A", "A": "H"}

    # --- goals
    events = [("H", rng.random() < 0.04) for _ in range(goals_h)] + \
             [("A", rng.random() < 0.04) for _ in range(goals_a)]
    rng.shuffle(events)
    minutes = sorted(rng.randint(1, 94) for _ in events)
    goals, score = [], {"H": 0, "A": 0}
    for number, (minute, (credit, own)) in enumerate(zip(minutes, events), start=1):
        scoring_side = opp[credit] if own else credit
        pool = [p for p in on_pitch(sides[scoring_side], minute) if p["pos"] != "GK"]
        scorer = weighted_pick(pool, [SCORER_WEIGHT[p["pos"]] for p in pool])
        assister, gtype = None, "Own Goal"
        if not own:
            gtype = weighted_pick(["Open Play", "Header", "Penalty", "Free Kick"], [60, 20, 12, 8])
            if gtype in ("Open Play", "Header") and rng.random() < 0.70:
                mates = [p for p in on_pitch(sides[credit], minute)
                         if p["pos"] != "GK" and p is not scorer]
                assister = weighted_pick(mates, [ASSIST_WEIGHT[p["pos"]] for p in mates])
        score[credit] += 1
        goals.append({"number": number, "minute": minute, "type": gtype, "scorer": scorer,
                      "assister": assister, "credit": credit, "own": own})
    assert score == {"H": goals_h, "A": goals_a}

    # --- team stats
    share_h = clamp(52 + 14 * math.log(ratio) + rng.gauss(0, 5), 30, 72)
    tstats = {}
    for key in ("H", "A"):
        non_og = sum(1 for g in goals if g["credit"] == key and not g["own"])
        sot = non_og + max(0, round(rng.gauss(2.8, 1.6)))
        shots = sot + max(0, round(rng.gauss(5, 2.5)))
        corners = max(0, round(shots * 0.4 + rng.gauss(0, 1.5)))
        xg = max(0.05, round(sot * 0.28 + (shots - sot) * 0.05 + rng.gauss(0, 0.25), 2))
        tstats[key] = {"non_og": non_og, "sot": sot, "shots": shots, "corners": corners, "xg": float(xg)}
    tstats["H"]["poss"] = round(share_h, 2)
    tstats["A"]["poss"] = round(100 - share_h, 2)

    # --- who played, player stats
    pstats = []
    for key in ("H", "A"):
        side = sides[key]
        played = side["starters"] + [s["in"] for s in side["subs"]]
        gk = next(p for p in side["starters"] if p["pos"] == "GK")
        shots_alloc = {p["id"]: 0 for p in played if p["pos"] != "GK"}
        for g in goals:
            if g["credit"] == key and not g["own"]:
                shots_alloc[g["scorer"]["id"]] += 1
        outfield = [p for p in played if p["pos"] != "GK"]
        for _ in range(tstats[key]["shots"] - sum(shots_alloc.values())):
            p = weighted_pick(outfield, [SHOT_WEIGHT[p["pos"]] for p in outfield])
            shots_alloc[p["id"]] += 1
        other = opp[key]
        for p in played:
            yc = weighted_pick([0, 1, 2], [86, 13.5, 0.5])
            rc = 1 if yc == 2 else (1 if rng.random() < 0.002 else 0)
            row = {"player": p, "yc": yc, "rc": rc}
            if p is gk:
                row["gk"] = (max(0, tstats[other]["sot"] - tstats[other]["non_og"]),
                             score[other])
            else:
                row["shots"] = shots_alloc[p["id"]]
            pstats.append(row)
        side["played"] = played

    # --- substitution numbering (both teams, by minute)
    all_subs = sorted(((s["minute"], k, s) for k in ("H", "A") for s in sides[k]["subs"]),
                      key=lambda x: (x[0], x[1]))
    subs = [{"number": n, "minute": m, "out": s["out"], "in": s["in"]}
            for n, (m, _, s) in enumerate(all_subs, start=1)]

    f.update(score=(score["H"], score["A"]), sides=sides, goals=goals, subs=subs,
             tstats=tstats, pstats=pstats)


for f in fixtures:
    simulate(f)

# ---------------------------------------------------------------- standings
rank_of = {}                                  # (league, season, team) -> rank
for L in LEAGUES:
    for label, _, _ in L["seasons"]:
        table = {t["id"]: [0, 0, 0] for t in teams if t["league"] == L["id"]}   # pts, gd, gf
        for f in fixtures:
            if f["league"] == L["id"] and f["season"] == label:
                hs, as_ = f["score"]
                for tid, gf, ga in ((f["home"], hs, as_), (f["away"], as_, hs)):
                    table[tid][0] += 3 if gf > ga else (1 if gf == ga else 0)
                    table[tid][1] += gf - ga
                    table[tid][2] += gf
        ordered = sorted(table, key=lambda t: (-table[t][0], -table[t][1], -table[t][2],
                                               team_by_id[t]["name"]))
        for r, tid in enumerate(ordered, start=1):
            rank_of[(L["id"], label, tid)] = r

# ---------------------------------------------------------------- emit SQL
lines = [
    "-- 03_sample_data.sql  |  Sample data (GENERATED by data_generator/generate_data.py)",
    "-- Real clubs; fictional players, managers, results and statistics.",
    "-- Run after 01_schema.sql and 02_triggers.sql:",
    "--   psql -U soccer_app -d soccer_analytics -f sql/03_sample_data.sql",
    "",
    "BEGIN;",
    "",
]


def insert(table, cols, rows, chunk=100):
    for i in range(0, len(rows), chunk):
        part = rows[i:i + chunk]
        lines.append(f"INSERT INTO {table} ({', '.join(cols)}) VALUES")
        lines.append(",\n".join("  (" + ", ".join(q(v) for v in r) + ")" for r in part) + ";")
    lines.append("")


insert("League", ["LeagueID", "Name", "Country"],
       [(L["id"], L["name"], L["country"]) for L in LEAGUES])
insert("Season", ["LeagueID", "SeasonLabel", "StartDate", "EndDate"],
       [(L["id"], lab, date.fromisoformat(s), date.fromisoformat(e))
        for L in LEAGUES for lab, s, e in L["seasons"]])
insert("Team", ["TeamID", "Name", "City", "FoundedYear"],
       [(t["id"], t["name"], t["city"], t["founded"]) for t in teams])
insert("Competes_In", ["TeamID", "LeagueID", "SeasonLabel", "FinalRank"],
       [(t["id"], L["id"], lab, rank_of[(L["id"], lab, t["id"])])
        for L in LEAGUES for lab, _, _ in L["seasons"]
        for t in teams if t["league"] == L["id"]])
insert("Person", ["PersonID", "FirstName", "LastName", "BirthDate"], people)
insert("PersonNationality", ["PersonID", "Nationality"], nationalities)
insert("Player", ["PersonID", "PreferredFoot"], players_tbl)
insert("PlayerPosition", ["PersonID", "Position"], positions_tbl)
insert("Coach", ["PersonID", "LicenseLevel"], coaches_tbl)
insert("Plays_For", ["PlayerID", "TeamID", "StartDate", "EndDate"], plays_for)
insert("Manages", ["CoachID", "TeamID", "StartDate", "EndDate"], manages)

insert("Match", ["MatchID", "LeagueID", "SeasonLabel", "HomeTeamID", "AwayTeamID",
                 "MatchDate", "Venue", "HomeScore", "AwayScore"],
       [(f["id"], f["league"], f["season"], f["home"], f["away"], f["date"],
         team_by_id[f["home"]]["stadium"], f["score"][0], f["score"][1]) for f in fixtures])

lineup_rows, goal_rows, sub_rows, tstat_rows = [], [], [], []
pstat_rows, gk_rows, of_rows = [], [], []
team_stat_id = player_stat_id = 1
for f in fixtures:
    for key in ("H", "A"):
        side = f["sides"][key]
        for p in side["starters"] + side["bench"]:
            lineup_rows.append((f["id"], p["id"], side["team"]["id"], p["pos"],
                                p in side["starters"], p["shirt"]))
        ts = f["tstats"][key]
        tstat_rows.append((team_stat_id, f["id"], side["team"]["id"], ts["poss"], ts["shots"],
                           ts["sot"], ts["corners"], ts["xg"]))
        team_stat_id += 1
    for g in f["goals"]:
        goal_rows.append((f["id"], g["number"], g["minute"], g["type"], g["scorer"]["id"],
                          g["assister"]["id"] if g["assister"] else None))
    for s in f["subs"]:
        sub_rows.append((f["id"], s["number"], s["minute"], s["out"]["id"], s["in"]["id"]))
    for row in f["pstats"]:
        pstat_rows.append((player_stat_id, f["id"], row["player"]["id"], row["yc"], row["rc"]))
        if "gk" in row:
            gk_rows.append((player_stat_id, row["gk"][0], row["gk"][1]))
        else:
            of_rows.append((player_stat_id, row["shots"]))
        player_stat_id += 1

insert("Lineup", ["MatchID", "PlayerID", "TeamID", "Position", "IsStarter", "ShirtNumber"], lineup_rows)
insert("Goal", ["MatchID", "GoalNumber", "Minute", "GoalType", "ScorerID", "AssisterID"], goal_rows)
insert("Substitution", ["MatchID", "SubNumber", "Minute", "PlayerOutID", "PlayerInID"], sub_rows)
insert("TeamMatchStats", ["TeamStatID", "MatchID", "TeamID", "Possession", "Shots",
                          "ShotsOnTarget", "Corners", "xG"], tstat_rows)
insert("PlayerMatchStats", ["PlayerStatID", "MatchID", "PlayerID", "YellowCards", "RedCards"], pstat_rows)
insert("GoalkeeperStats", ["PlayerStatID", "Saves", "GoalsConceded"], gk_rows)
insert("OutfieldStats", ["PlayerStatID", "Shots"], of_rows)

lines += ["COMMIT;", "", SEQUENCE_MARKER,
          "-- Move auto-increment counters past the IDs inserted above so the app's",
          "-- own INSERTs (Add_Match, etc.) get fresh IDs.",
          "SELECT setval(pg_get_serial_sequence('person','personid'),            (SELECT MAX(PersonID) FROM Person));",
          "SELECT setval(pg_get_serial_sequence('league','leagueid'),            (SELECT MAX(LeagueID) FROM League));",
          "SELECT setval(pg_get_serial_sequence('team','teamid'),                (SELECT MAX(TeamID) FROM Team));",
          "SELECT setval(pg_get_serial_sequence('match','matchid'),              (SELECT MAX(MatchID) FROM Match));",
          "SELECT setval(pg_get_serial_sequence('teammatchstats','teamstatid'),  (SELECT MAX(TeamStatID) FROM TeamMatchStats));",
          "SELECT setval(pg_get_serial_sequence('playermatchstats','playerstatid'), (SELECT MAX(PlayerStatID) FROM PlayerMatchStats));",
          ""]

OUT_FILE.write_text("\n".join(lines), encoding="utf-8")

print(f"Wrote {OUT_FILE}")
print(f"  teams={len(teams)} people={len(people)} (players={len(players_tbl)}, coaches={len(coaches_tbl)})")
print(f"  matches={len(fixtures)} goals={len(goal_rows)} subs={len(sub_rows)} lineup rows={len(lineup_rows)}")
print(f"  team stat rows={len(tstat_rows)} player stat rows={len(pstat_rows)}")
