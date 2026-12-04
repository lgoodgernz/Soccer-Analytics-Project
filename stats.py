#Statistics
from datetime import date

import lookup
from db import ValidationError, fetch_all, fetch_one, transaction
from ui import (ask, ask_choice, ask_date, ask_float, ask_int, banner, print_pairs,
                print_table)


#Function 6: Update_Team_Stats
def update_team_stats(conn, match_id, team_id, possession=None, shots=None,
                      shots_on_target=None, corners=None, xg=None):
    """Update a team's stats for a match. A value of None keeps the current value.
    Returns (new_values_dict, warning_or_None).
    """
    with transaction(conn) as cur:
        cur.execute("""SELECT Possession, Shots, ShotsOnTarget, Corners, xG
                       FROM TeamMatchStats WHERE MatchID = %s AND TeamID = %s FOR UPDATE""",
                    (match_id, team_id))
        old = cur.fetchone()
        if old is None:
            raise ValidationError(f"Team {team_id} has no stats row for match {match_id}. "
                                  "Check the IDs (a stats row is created by Add Match).")
        new = {"possession": possession if possession is not None else old[0],
               "shots": shots if shots is not None else old[1],
               "shots_on_target": shots_on_target if shots_on_target is not None else old[2],
               "corners": corners if corners is not None else old[3],
               "xg": xg if xg is not None else old[4]}

        if new["possession"] is not None and not 0 <= new["possession"] <= 100:
            raise ValidationError("Possession must be between 0 and 100.")
        for name in ("shots", "shots_on_target", "corners", "xg"):
            if new[name] is not None and new[name] < 0:
                raise ValidationError(f"{name.replace('_', ' ').title()} cannot be negative.")

        if new["xg"] is not None and new["xg"] > 99.99:
            raise ValidationError("xG cannot be higher than 99.99.")

        
        if (new["shots"] is not None and new["shots_on_target"] is not None
                and new["shots_on_target"] > new["shots"]):
            raise ValidationError("Shots on target cannot be higher than total shots.")

        cur.execute("""UPDATE TeamMatchStats
                       SET Possession = %s, Shots = %s, ShotsOnTarget = %s, Corners = %s, xG = %s
                       WHERE MatchID = %s AND TeamID = %s""",
                    (new["possession"], new["shots"], new["shots_on_target"], new["corners"],
                     new["xg"], match_id, team_id))

        # Friendly warning if the two teams' possession no longer adds up to 100
        cur.execute("SELECT SUM(Possession), COUNT(Possession) FROM TeamMatchStats WHERE MatchID = %s",
                    (match_id,))
        total, filled = cur.fetchone()
        warning = None
        if filled == 2 and abs(float(total) - 100) > 0.01:
            warning = (f"Note: the two teams' possession now adds up to {float(total):.2f}, "
                       "not 100. Update the other team too.")
    return new, warning


def update_team_stats_cli(conn):
    banner("Function 6: Update a team's match stats")
    match_id = ask_int("Match ID", lookup=lambda: lookup.recent_matches(conn))
    lookup.match_teams(conn, match_id)
    team_id = ask_int("Team ID", lookup=lambda: lookup.match_teams(conn, match_id))
    print("  Press Enter to keep a value unchanged.")
    possession = ask_float("Possession % (0-100)", required=False, lo=0, hi=100)
    shots = ask_int("Shots", required=False, lo=0)
    on_target = ask_int("Shots on target", required=False, lo=0)
    corners = ask_int("Corners", required=False, lo=0)
    xg = ask_float("xG (expected goals)", required=False, lo=0, hi=99.99)
    new, warning = update_team_stats(conn, match_id, team_id, possession, shots, on_target, corners, xg)
    print("\nStats updated. Current values:")
    print_pairs([("Possession %", new["possession"]), ("Shots", new["shots"]),
                 ("Shots on target", new["shots_on_target"]), ("Corners", new["corners"]),
                 ("xG", new["xg"])])
    if warning:
        print(f"\n{warning}")



RECORD_SQL = """
    WITH r AS (
        SELECT CASE WHEN m.HomeTeamID = %s THEN m.HomeScore ELSE m.AwayScore END AS gf,
               CASE WHEN m.HomeTeamID = %s THEN m.AwayScore ELSE m.HomeScore END AS ga
        FROM Match m
        WHERE (m.HomeTeamID = %s OR m.AwayTeamID = %s) AND {where})
    SELECT COUNT(*),
           COALESCE(SUM(CASE WHEN gf > ga THEN 1 ELSE 0 END), 0),
           COALESCE(SUM(CASE WHEN gf = ga THEN 1 ELSE 0 END), 0),
           COALESCE(SUM(CASE WHEN gf < ga THEN 1 ELSE 0 END), 0),
           COALESCE(SUM(gf), 0), COALESCE(SUM(ga), 0)
    FROM r"""

TEAM_STATS_SQL = """
    SELECT AVG(ts.Possession), AVG(ts.Shots), AVG(ts.ShotsOnTarget), SUM(ts.Corners),
           AVG(ts.xG), MAX(ts.xG), MIN(ts.xG), MAX(ts.Shots), MIN(ts.Shots), COUNT(ts.Shots)
    FROM TeamMatchStats ts JOIN Match m ON m.MatchID = ts.MatchID
    WHERE ts.TeamID = %s AND {where}"""

SEASON_FILTER = "m.LeagueID = %s AND m.SeasonLabel = %s"
DATE_FILTER = "m.MatchDate BETWEEN %s AND %s"


def _team_name(conn, team_id):
    row = fetch_one(conn, "SELECT Name FROM Team WHERE TeamID = %s", (team_id,))
    if row is None:
        raise ValidationError(f"Team {team_id} does not exist.")
    return row[0]


def _team_record(conn, team_id, where, params):
    """Matches, wins, draws, losses, goals for/against and points for one team."""
    played, wins, draws, losses, gf, ga = fetch_one(
        conn, RECORD_SQL.format(where=where), (team_id,) * 4 + tuple(params))
    return {"played": played, "wins": wins, "draws": draws, "losses": losses,
            "gf": gf, "ga": ga, "points": 3 * wins + draws}


def _team_stat_aggregates(conn, team_id, where, params):
    keys = ["avg_possession", "avg_shots", "avg_on_target", "total_corners", "avg_xg",
            "max_xg", "min_xg", "max_shots", "min_shots", "matches_with_stats"]
    row = fetch_one(conn, TEAM_STATS_SQL.format(where=where), (team_id,) + tuple(params))
    return dict(zip(keys, row))


#Function 14: Team_Season_Summary
def team_season_summary(conn, team_id, league_id, season):
    """One team's record, average stats and match list for a league season."""
    row = fetch_one(conn, """SELECT t.Name, c.FinalRank FROM Competes_In c
                             JOIN Team t ON t.TeamID = c.TeamID
                             WHERE c.TeamID = %s AND c.LeagueID = %s AND c.SeasonLabel = %s""",
                    (team_id, league_id, season))
    if row is None:
        raise ValidationError(f"Team {team_id} did not compete in league {league_id}, season {season}.")
    name, final_rank = row
    params = (league_id, season)
    record = _team_record(conn, team_id, SEASON_FILTER, params)
    averages = _team_stat_aggregates(conn, team_id, SEASON_FILTER, params)

    _, match_rows = fetch_all(conn, """
        SELECT m.MatchDate, m.HomeTeamID, h.Name, a.Name, m.HomeScore, m.AwayScore
        FROM Match m JOIN Team h ON h.TeamID = m.HomeTeamID JOIN Team a ON a.TeamID = m.AwayTeamID
        WHERE m.LeagueID = %s AND m.SeasonLabel = %s AND (m.HomeTeamID = %s OR m.AwayTeamID = %s)
        ORDER BY m.MatchDate, m.MatchID""", (league_id, season, team_id, team_id))
    matches_list = []
    for match_date, home_id, home, away, hs, as_ in match_rows:
        at_home = home_id == team_id
        gf, ga = (hs, as_) if at_home else (as_, hs)
        matches_list.append([match_date, "Home" if at_home else "Away", away if at_home else home,
                             f"{gf} - {ga}", "W" if gf > ga else ("D" if gf == ga else "L")])
    return {"name": name, "final_rank": final_rank, "record": record, "averages": averages,
            "matches": (["Date", "H/A", "Opponent", "Score", "Result"], matches_list)}


def team_season_summary_cli(conn):
    banner("Function 14: Team season summary")
    league_id = ask_int("League ID", lookup=lambda: lookup.list_leagues(conn))
    season = ask("Season label, e.g. 2025/26")
    team_id = ask_int("Team ID", lookup=lambda: lookup.list_teams(conn, league_id))
    s = team_season_summary(conn, team_id, league_id, season)
    r, a = s["record"], s["averages"]
    print(f"\n{s['name']} - {season}   (final league position: {s['final_rank'] or 'not set'})\n")
    print_pairs([("Matches played", r["played"]), ("Wins", r["wins"]), ("Draws", r["draws"]),
                 ("Losses", r["losses"]), ("Goals for", r["gf"]), ("Goals against", r["ga"]),
                 ("Points (3 per win, 1 per draw)", r["points"])])
    print(f"\n  Match statistics (from {a['matches_with_stats']} match(es) with stats recorded)")
    print_pairs([("Average possession %", a["avg_possession"]), ("Average shots", a["avg_shots"]),
                 ("Average shots on target", a["avg_on_target"]), ("Total corners", a["total_corners"]),
                 ("Highest xG in a match", a["max_xg"]), ("Lowest xG in a match", a["min_xg"])])
    print_table(*s["matches"], title="Match by match")


#Function 16: Compare_Teams
def compare_teams(conn, team_a, team_b, start, end):
    """Side-by-side record and statistics for two teams over a date range.

    Returns (columns, rows) ready to print: Statistic | Team A | Team B.
    """
    if team_a == team_b:
        raise ValidationError("Please choose two different teams.")
    if start > end:
        raise ValidationError("The start date must be on or before the end date.")
    names = [_team_name(conn, team_a), _team_name(conn, team_b)]
    params = (start, end)
    records = [_team_record(conn, t, DATE_FILTER, params) for t in (team_a, team_b)]
    stats = [_team_stat_aggregates(conn, t, DATE_FILTER, params) for t in (team_a, team_b)]
    spec = [("Matches played", records, "played"), ("Wins", records, "wins"),
            ("Draws", records, "draws"), ("Losses", records, "losses"),
            ("Goals for", records, "gf"), ("Goals against", records, "ga"),
            ("Points", records, "points"),
            ("Average possession %", stats, "avg_possession"), ("Average shots", stats, "avg_shots"),
            ("Average shots on target", stats, "avg_on_target"),
            ("Total corners", stats, "total_corners"), ("Average xG", stats, "avg_xg"),
            ("Most shots in a match", stats, "max_shots"), ("Fewest shots in a match", stats, "min_shots")]
    rows = [[label, source[0][key], source[1][key]] for label, source, key in spec]
    return ["Statistic", names[0], names[1]], rows


def compare_teams_cli(conn):
    banner("Function 16: Compare two teams")
    team_a = ask_int("First team ID", lookup=lambda: lookup.list_teams(conn))
    team_b = ask_int("Second team ID", lookup=lambda: lookup.list_teams(conn))
    start = ask_date("From date")
    end = ask_date("To date")
    columns, rows = compare_teams(conn, team_a, team_b, start, end)
    print_table(columns, rows, f"Comparison, {start} to {end}")


#Function 17: Possession_vs_Outcome
MEASURES = {"possession": ("Possession", "Possession Percentage"), "xG": ("xG", "xG")}


def possession_vs_outcome(conn, measure, league_id=None, season=None):
    """Matches where the team with MORE possession (or xG) still lost.

    Returns (columns, rows, matches_searched, matches_found).
    """
    if measure not in MEASURES:
        raise ValidationError("Choose 'possession' or 'xG'.")
    column, label = MEASURES[measure]              # fixed column name, not user text
    base = f"""
        FROM Match m
        JOIN Team h ON h.TeamID = m.HomeTeamID
        JOIN Team a ON a.TeamID = m.AwayTeamID
        JOIN TeamMatchStats hs ON hs.MatchID = m.MatchID AND hs.TeamID = m.HomeTeamID
        JOIN TeamMatchStats aws ON aws.MatchID = m.MatchID AND aws.TeamID = m.AwayTeamID
        WHERE hs.{column} IS NOT NULL AND aws.{column} IS NOT NULL"""
    params = []
    if league_id is not None:
        base += " AND m.LeagueID = %s"
        params.append(league_id)
    if season is not None:
        base += " AND m.SeasonLabel = %s"
        params.append(season)

    searched = fetch_one(conn, "SELECT COUNT(*) " + base, params)[0]
    columns, rows = fetch_all(conn, f"""
        SELECT m.MatchID AS "Match ID", m.MatchDate AS "Date", h.Name AS "Home Team",
               CAST(m.HomeScore AS TEXT) || ' - ' || CAST(m.AwayScore AS TEXT) AS "Score",
               a.Name AS "Away Team", hs.{column} AS "Home {label}", aws.{column} AS "Away {label}",
               CASE WHEN m.HomeScore < m.AwayScore THEN h.Name ELSE a.Name END AS "Team that lost"
        {base}
          AND ((hs.{column} > aws.{column} AND m.HomeScore < m.AwayScore)
            OR (aws.{column} > hs.{column} AND m.AwayScore < m.HomeScore))
        ORDER BY m.MatchDate, m.MatchID""", params)
    return columns, rows, searched, len(rows)


def possession_vs_outcome_cli(conn):
    banner("Function 17: Did the team with more possession / xG lose?")
    measure = ask_choice("Compare by", list(MEASURES))
    league_id = ask_int("League ID", required=False, lookup=lambda: lookup.list_leagues(conn))
    season = ask("Season label, e.g. 2025/26", required=False)
    columns, rows, searched, found = possession_vs_outcome(conn, measure, league_id, season)
    print_table(columns, rows, f"Matches where the team with higher {MEASURES[measure][1]} lost")
    share = 100.0 * found / searched if searched else 0.0
    print(f"\n{found} of {searched} matches searched ({share:.1f}%) were won by the team "
          f"with LOWER {MEASURES[measure][1]}.")
