# Player functions: Add_Lineup_Entry (2), Record_Player_Stats (5), Transfer_Player (8), Search_Players (13), Player_Stats_Summary (15)
from datetime import date
import lookup
from db import ValidationError, fetch_all, fetch_one, transaction
from ui import (ask, ask_choice, ask_date, ask_int, ask_yes_no, banner, print_pairs,
                print_table)

POSITIONS = ["GK", "DF", "MF", "FW"]
MAX_STARTERS = 11


#Function 2: Add_Lineup_Entry
def add_lineup_entry(conn, match_id, player_id, team_id, position, is_starter, shirt_number=None):
    """Put a player in a match's lineup (starter or bench)."""
    if position not in POSITIONS:
        raise ValidationError(f"Position must be one of: {', '.join(POSITIONS)}.")
    if shirt_number is not None and not 1 <= shirt_number <= 99:
        raise ValidationError("Shirt number must be between 1 and 99.")

    with transaction(conn) as cur:
        cur.execute("SELECT HomeTeamID, AwayTeamID, MatchDate FROM Match WHERE MatchID = %s "
                    "FOR UPDATE", (match_id,))
        match = cur.fetchone()
        if match is None:
            raise ValidationError(f"Match {match_id} does not exist.")
        home_id, away_id, match_date = match
        if team_id not in (home_id, away_id):
            raise ValidationError(f"Team {team_id} is not the home or away team of match {match_id}.")

        cur.execute("SELECT 1 FROM Player WHERE PersonID = %s", (player_id,))
        if cur.fetchone() is None:
            raise ValidationError(f"Player {player_id} does not exist.")

        cur.execute("""SELECT 1 FROM Plays_For
                       WHERE PlayerID = %s AND TeamID = %s AND StartDate <= %s
                         AND (EndDate IS NULL OR EndDate >= %s)""",
                    (player_id, team_id, match_date, match_date))
        if cur.fetchone() is None:
            raise ValidationError(f"Player {player_id} did not play for team {team_id} on {match_date}.")

        cur.execute("SELECT 1 FROM Lineup WHERE MatchID = %s AND PlayerID = %s", (match_id, player_id))
        if cur.fetchone() is not None:
            raise ValidationError(f"Player {player_id} is already in the lineup of match {match_id}.")

        if is_starter:
            cur.execute("SELECT COUNT(*) FROM Lineup WHERE MatchID = %s AND TeamID = %s AND IsStarter",
                        (match_id, team_id))
            if cur.fetchone()[0] >= MAX_STARTERS:
                raise ValidationError(f"Team {team_id} already has {MAX_STARTERS} starters in this match.")
        if shirt_number is not None:
            cur.execute("SELECT 1 FROM Lineup WHERE MatchID = %s AND TeamID = %s AND ShirtNumber = %s",
                        (match_id, team_id, shirt_number))
            if cur.fetchone() is not None:
                raise ValidationError(f"Shirt number {shirt_number} is already used by this team in this match.")

        cur.execute("""INSERT INTO Lineup (MatchID, PlayerID, TeamID, Position, IsStarter, ShirtNumber)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (match_id, player_id, team_id, position, bool(is_starter), shirt_number))


def add_lineup_entry_cli(conn):
    banner("Function 2: Add a player to a match lineup")
    match_id = ask_int("Match ID", lookup=lambda: lookup.recent_matches(conn))
    lookup.match_teams(conn, match_id)
    team_id = ask_int("Team ID", lookup=lambda: lookup.match_teams(conn, match_id))
    player_id = ask_int("Player ID", lookup=lambda: lookup.team_squad(conn, team_id))
    _, rows = fetch_all(conn, "SELECT Position FROM PlayerPosition WHERE PersonID = %s ORDER BY 1",
                        (player_id,))
    if rows:
        print(f"  This player's registered positions: {', '.join(r[0] for r in rows)}")
    position = ask_choice("Position in this match", POSITIONS)
    is_starter = ask_yes_no("Starter? (No = bench)", default=True)
    shirt = ask_int("Shirt number", required=False, lo=1, hi=99)
    add_lineup_entry(conn, match_id, player_id, team_id, position, is_starter, shirt)
    print(f"\nPlayer {player_id} added to the lineup of match {match_id} "
          f"({'starter' if is_starter else 'bench'}).")


#Function 5: Record_Player_Stats
def lineup_position(conn, match_id, player_id):
    """Position the player has in this match's lineup (decides which stats to ask for)."""
    row = fetch_one(conn, "SELECT Position FROM Lineup WHERE MatchID = %s AND PlayerID = %s",
                    (match_id, player_id))
    if row is None:
        raise ValidationError(f"Player {player_id} is not in the lineup of match {match_id}.")
    return row[0]


def record_player_stats(conn, match_id, player_id, yellow, red,
                        saves=None, goals_conceded=None, shots=None):
    """Save one player's match stats in PlayerMatchStats + the right subtype table.

    Goalkeepers need saves and goals_conceded; everyone else needs shots.
    Returns (PlayerStatID, "goalkeeper" or "outfield").
    """
    if not 0 <= yellow <= 2:
        raise ValidationError("Yellow cards must be 0, 1 or 2.")
    if not 0 <= red <= 1:
        raise ValidationError("Red cards must be 0 or 1.")

    with transaction(conn) as cur:
        cur.execute("SELECT Position, IsStarter FROM Lineup WHERE MatchID = %s AND PlayerID = %s",
                    (match_id, player_id))
        row = cur.fetchone()
        if row is None:
            raise ValidationError(f"Player {player_id} is not in the lineup of match {match_id}.")
        position, is_starter = row
        if not is_starter:
            cur.execute("SELECT 1 FROM Substitution WHERE MatchID = %s AND PlayerInID = %s",
                        (match_id, player_id))
            if cur.fetchone() is None:
                raise ValidationError("That player was an unused substitute, so there are no stats to record.")
        cur.execute("SELECT 1 FROM PlayerMatchStats WHERE MatchID = %s AND PlayerID = %s",
                    (match_id, player_id))
        if cur.fetchone() is not None:
            raise ValidationError("Stats for this player in this match have already been recorded.")

        is_gk = position == "GK"
        if is_gk:
            if saves is None or goals_conceded is None:
                raise ValidationError("Goalkeepers need Saves and GoalsConceded.")
            if saves < 0 or goals_conceded < 0:
                raise ValidationError("Saves and GoalsConceded cannot be negative.")
        else:
            if shots is None:
                raise ValidationError("Outfield players need Shots.")
            if shots < 0:
                raise ValidationError("Shots cannot be negative.")

        cur.execute("""INSERT INTO PlayerMatchStats (MatchID, PlayerID, YellowCards, RedCards)
                       VALUES (%s, %s, %s, %s) RETURNING PlayerStatID""",
                    (match_id, player_id, yellow, red))
        stat_id = cur.fetchone()[0]
        if is_gk:
            cur.execute("INSERT INTO GoalkeeperStats (PlayerStatID, Saves, GoalsConceded) "
                        "VALUES (%s, %s, %s)", (stat_id, saves, goals_conceded))
        else:
            cur.execute("INSERT INTO OutfieldStats (PlayerStatID, Shots) VALUES (%s, %s)",
                        (stat_id, shots))
    return stat_id, ("goalkeeper" if is_gk else "outfield")


def record_player_stats_cli(conn):
    banner("Function 5: Record a player's match stats")
    match_id = ask_int("Match ID", lookup=lambda: lookup.recent_matches(conn))
    player_id = ask_int("Player ID", lookup=lambda: lookup.show_lineup(conn, match_id))
    position = lineup_position(conn, match_id, player_id)
    yellow = ask_int("Yellow cards (0-2)", lo=0, hi=2)
    red = ask_int("Red cards (0-1)", lo=0, hi=1)
    saves = conceded = shots = None
    if position == "GK":
        print("  This player is a goalkeeper, so goalkeeper stats are needed.")
        saves = ask_int("Saves", lo=0)
        conceded = ask_int("Goals conceded", lo=0)
    else:
        shots = ask_int("Shots", lo=0)
    stat_id, kind = record_player_stats(conn, match_id, player_id, yellow, red, saves, conceded, shots)
    print(f"\nStats saved (PlayerStatID {stat_id}, {kind} record).")


#Function 8: Transfer_Player
def transfer_player(conn, player_id, new_team_id, transfer_date):
    """Close the player's current Plays_For row and open one for the new team.

    Returns (old_team_name, new_team_name).
    """
    with transaction(conn) as cur:
        cur.execute("SELECT 1 FROM Player WHERE PersonID = %s", (player_id,))
        if cur.fetchone() is None:
            raise ValidationError(f"Player {player_id} does not exist.")
        cur.execute("SELECT Name FROM Team WHERE TeamID = %s", (new_team_id,))
        new_team = cur.fetchone()
        if new_team is None:
            raise ValidationError(f"Team {new_team_id} does not exist.")

        cur.execute("""SELECT pf.TeamID, pf.StartDate, t.Name
                       FROM Plays_For pf JOIN Team t ON t.TeamID = pf.TeamID
                       WHERE pf.PlayerID = %s AND pf.EndDate IS NULL FOR UPDATE OF pf""", (player_id,))
        current = cur.fetchone()
        if current is None:
            raise ValidationError(f"Player {player_id} has no current team to transfer from.")
        old_team_id, start_date, old_team_name = current
        if old_team_id == new_team_id:
            raise ValidationError("The player already plays for that team.")
        if transfer_date <= start_date:
            raise ValidationError(f"The transfer date must be after the current contract start ({start_date}).")

        cur.execute("""SELECT MAX(m.MatchDate) FROM Lineup l JOIN Match m ON m.MatchID = l.MatchID
                       WHERE l.PlayerID = %s AND l.TeamID = %s""", (player_id, old_team_id))
        last_match = cur.fetchone()[0]
        if last_match is not None and transfer_date <= last_match:
            raise ValidationError(f"The player played for {old_team_name} on {last_match}, "
                                  "so the transfer date must be after that.")

        cur.execute("UPDATE Plays_For SET EndDate = %s WHERE PlayerID = %s AND TeamID = %s AND StartDate = %s",
                    (transfer_date, player_id, old_team_id, start_date))
        cur.execute("INSERT INTO Plays_For (PlayerID, TeamID, StartDate, EndDate) VALUES (%s, %s, %s, NULL)",
                    (player_id, new_team_id, transfer_date))
    return old_team_name, new_team[0]


def transfer_player_cli(conn):
    banner("Function 8: Transfer a player")
    player_id = ask_int("Player ID", lookup=lambda: lookup.find_players(conn))
    row = fetch_one(conn, """SELECT pe.FirstName || ' ' || pe.LastName, t.Name
                             FROM Person pe
                             LEFT JOIN Plays_For pf ON pf.PlayerID = pe.PersonID AND pf.EndDate IS NULL
                             LEFT JOIN Team t ON t.TeamID = pf.TeamID
                             WHERE pe.PersonID = %s""", (player_id,))
    if row is None:
        raise ValidationError(f"Player {player_id} does not exist.")
    print(f"  {row[0]} currently plays for: {row[1] or '(no team)'}")
    new_team = ask_int("New team ID", lookup=lambda: lookup.list_teams(conn))
    transfer_date = ask_date("Transfer date")
    if not ask_yes_no("Confirm transfer?", default=True):
        print("Cancelled. Nothing was changed.")
        return
    old_name, new_name = transfer_player(conn, player_id, new_team, transfer_date)
    print(f"\nTransfer complete: {row[0]} moved from {old_name} to {new_name} on {transfer_date}.")


#Function 13: Search_Players
def calculate_age(born, today=None):
    """Age in whole years (derived from BirthDate; it is not stored)."""
    today = today or date.today()
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def search_players(conn, name=None, position=None, team_id=None, league_id=None, today=None):
    """Find players that fit EVERY filter given (all optional).

    Joins Person, Player, the current Plays_For row and Team; filters by league
    through Competes_In. Returns (column_names, rows).
    """
    joins, join_params, conditions, params = [], [], [], []
    if league_id is not None:
        joins.append("JOIN (SELECT DISTINCT TeamID FROM Competes_In WHERE LeagueID = %s) lg "
                     "ON lg.TeamID = pf.TeamID")
        join_params.append(league_id)
    if name:
        pattern = f"%{name.strip().lower()}%"
        conditions.append("(LOWER(pe.FirstName) LIKE %s OR LOWER(pe.LastName) LIKE %s "
                          "OR LOWER(pe.FirstName || ' ' || pe.LastName) LIKE %s)")
        params += [pattern, pattern, pattern]
    if position:
        if position not in POSITIONS:
            raise ValidationError(f"Position must be one of: {', '.join(POSITIONS)}.")
        conditions.append("EXISTS (SELECT 1 FROM PlayerPosition pp "
                          "WHERE pp.PersonID = pe.PersonID AND pp.Position = %s)")
        params.append(position)
    if team_id is not None:
        conditions.append("pf.TeamID = %s")
        params.append(team_id)

    sql = """SELECT pe.PersonID, pe.FirstName || ' ' || pe.LastName, pe.BirthDate, t.Name
             FROM Person pe
             JOIN Player p ON p.PersonID = pe.PersonID
             LEFT JOIN Plays_For pf ON pf.PlayerID = p.PersonID AND pf.EndDate IS NULL
             LEFT JOIN Team t ON t.TeamID = pf.TeamID """ + " ".join(joins)
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY pe.LastName, pe.FirstName"
    _, found = fetch_all(conn, sql, join_params + params)

    positions = {}
    if found:
        ids = [r[0] for r in found]
        _, pos_rows = fetch_all(
            conn, f"SELECT PersonID, Position FROM PlayerPosition WHERE PersonID IN "
                  f"({', '.join(['%s'] * len(ids))}) ORDER BY PersonID, Position", ids)
        for pid, pos in pos_rows:
            positions.setdefault(pid, []).append(pos)
    rows = [[pid, name_, calculate_age(born, today), ", ".join(positions.get(pid, [])), team or "-"]
            for pid, name_, born, team in found]
    return ["Player ID", "Name", "Age", "Position(s)", "Current Team"], rows


def search_players_cli(conn):
    banner("Function 13: Search players")
    print("  Every filter is optional - press Enter to skip it.")
    name = ask("Name (part of first or last name)", required=False)
    position = ask_choice("Position", POSITIONS, required=False)
    team_id = ask_int("Team ID", required=False, lookup=lambda: lookup.list_teams(conn))
    league_id = ask_int("League ID", required=False, lookup=lambda: lookup.list_leagues(conn))
    columns, rows = search_players(conn, name, position, team_id, league_id)
    shown = rows[:40]
    print_table(columns, shown, f"{len(rows)} player(s) found"
                + (f" (showing the first {len(shown)} - add a filter to narrow down)"
                   if len(rows) > len(shown) else ""))
    if not rows:
        return
    player_id = ask_int("\nEnter a Player ID to see that player's stats (Enter to skip)", required=False)
    if player_id is not None:
        player_stats_for(conn, player_id)


#Function 15: Player_Stats_Summary
MATCH_LENGTH = 90     

MINUTES_SQL = """
    WITH played AS (
        SELECT l.MatchID AS match_id,
               CASE WHEN l.IsStarter THEN COALESCE(so.Minute, %s)
                    WHEN si.Minute IS NULL THEN 0
                    ELSE COALESCE(so.Minute, %s) - si.Minute END AS minutes
        FROM Lineup l
        JOIN Match m ON m.MatchID = l.MatchID
        LEFT JOIN Substitution so ON so.MatchID = l.MatchID AND so.PlayerOutID = l.PlayerID
        LEFT JOIN Substitution si ON si.MatchID = l.MatchID AND si.PlayerInID = l.PlayerID
        WHERE l.PlayerID = %s AND m.MatchDate BETWEEN %s AND %s)
    SELECT COALESCE(SUM(CASE WHEN minutes > 0 THEN 1 ELSE 0 END), 0),
           COALESCE(SUM(CASE WHEN minutes > 0 THEN minutes ELSE 0 END), 0)
    FROM played"""


def player_stats_summary(conn, player_id, start=None, end=None, today=None):
    """Career or date-range statistics for one player.

    Appearances and minutes come from Lineup + Substitution (a starter plays until
    subbed off, a substitute from the minute he came on, full match = 90).
    Goals/assists come from Goal, cards and shots from PlayerMatchStats.
    Own goals are NOT counted as goals scored. Returns a dict.
    """
    person = fetch_one(conn, """SELECT pe.FirstName || ' ' || pe.LastName, pe.BirthDate
                                FROM Person pe JOIN Player p ON p.PersonID = pe.PersonID
                                WHERE pe.PersonID = %s""", (player_id,))
    if person is None:
        raise ValidationError(f"Player {player_id} does not exist.")
    if start is not None and end is not None and start > end:
        raise ValidationError("The start date must be on or before the end date.")
    low, high = start or date(1900, 1, 1), end or date(2999, 12, 31)

    appearances, minutes = fetch_one(
        conn, MINUTES_SQL, (MATCH_LENGTH, MATCH_LENGTH, player_id, low, high))

    yellow, red, shots, saves, conceded, gk_rows = fetch_one(conn, """
        SELECT COALESCE(SUM(ps.YellowCards), 0), COALESCE(SUM(ps.RedCards), 0),
               COALESCE(SUM(os.Shots), 0), COALESCE(SUM(gk.Saves), 0),
               COALESCE(SUM(gk.GoalsConceded), 0), COUNT(gk.PlayerStatID)
        FROM PlayerMatchStats ps
        JOIN Match m ON m.MatchID = ps.MatchID
        LEFT JOIN OutfieldStats os ON os.PlayerStatID = ps.PlayerStatID
        LEFT JOIN GoalkeeperStats gk ON gk.PlayerStatID = ps.PlayerStatID
        WHERE ps.PlayerID = %s AND m.MatchDate BETWEEN %s AND %s""", (player_id, low, high))

    goals, own_goals, assists = fetch_one(conn, """
        SELECT COALESCE(SUM(CASE WHEN g.ScorerID = %s AND g.GoalType <> 'Own Goal' THEN 1 ELSE 0 END), 0),
               COALESCE(SUM(CASE WHEN g.ScorerID = %s AND g.GoalType = 'Own Goal' THEN 1 ELSE 0 END), 0),
               COALESCE(SUM(CASE WHEN g.AssisterID = %s THEN 1 ELSE 0 END), 0)
        FROM Goal g JOIN Match m ON m.MatchID = g.MatchID
        WHERE (g.ScorerID = %s OR g.AssisterID = %s) AND m.MatchDate BETWEEN %s AND %s""",
        (player_id, player_id, player_id, player_id, player_id, low, high))

    team_row = fetch_one(conn, """SELECT t.Name FROM Plays_For pf JOIN Team t ON t.TeamID = pf.TeamID
                                  WHERE pf.PlayerID = %s AND pf.EndDate IS NULL""", (player_id,))
    _, pos_rows = fetch_all(conn, "SELECT Position FROM PlayerPosition WHERE PersonID = %s ORDER BY 1",
                            (player_id,))
    return {"name": person[0], "age": calculate_age(person[1], today),
            "positions": ", ".join(r[0] for r in pos_rows), "team": team_row[0] if team_row else None,
            "appearances": appearances, "minutes": minutes, "yellow": yellow, "red": red,
            "goals": goals, "own_goals": own_goals, "assists": assists, "shots": shots,
            "goals_per_90": goals * 90 / minutes if minutes else None,
            "conversion": goals / shots if shots else None,
            "is_goalkeeper": gk_rows > 0, "saves": saves, "conceded": conceded,
            "start": start, "end": end}


def print_player_stats(s):
    period = (f"{s['start'] or 'start'} to {s['end'] or 'today'}"
              if s["start"] or s["end"] else "all matches in the database")
    print(f"\n{s['name']}  |  age {s['age']}  |  {s['positions'] or '-'}  |  {s['team'] or 'no current team'}")
    print(f"Period: {period}\n")
    pairs = [("Appearances", s["appearances"]), ("Minutes played", s["minutes"]),
             ("Goals", s["goals"]), ("Assists", s["assists"]), ("Own goals", s["own_goals"]),
             ("Goals per 90 minutes",
              f"{s['goals_per_90']:.2f}" if s["goals_per_90"] is not None else "n/a (no minutes played)"),
             ("Total shots", s["shots"]),
             ("Shot conversion rate",
              f"{100 * s['conversion']:.1f}%" if s["conversion"] is not None else "n/a (no shots recorded)"),
             ("Yellow cards", s["yellow"]), ("Red cards", s["red"])]
    if s["is_goalkeeper"]:
        pairs += [("Saves", s["saves"]), ("Goals conceded", s["conceded"])]
    print_pairs(pairs)


def player_stats_for(conn, player_id):
    """Ask for an optional date range, then show one player's summary."""
    print("  Leave the dates blank to include every match.")
    start = ask_date("From date", required=False)
    end = ask_date("To date", required=False)
    print_player_stats(player_stats_summary(conn, player_id, start, end))


def player_stats_cli(conn):
    banner("Function 15: Player stats summary")
    player_id = ask_int("Player ID", lookup=lambda: lookup.find_players(conn))
    player_stats_for(conn, player_id)
