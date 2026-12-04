# Match functions: Add_Match (1), Add_Goal (3), Add_Substitution (4), Update_Match (7), Delete_Goal (9), Delete_Match (10), Search_Matches (11), View_Match_Detail (12)
#Each function comes in two parts, a logic function that validates the input and changes the database,and a _cli function that prompts the user and prints the result.

import lookup
from db import ValidationError, fetch_all, fetch_one, transaction
from ui import (ask, ask_choice, ask_date, ask_int, ask_yes_no, banner,
                print_table)

GOAL_TYPES = ["Open Play", "Header", "Penalty", "Free Kick", "Own Goal"]
OWN_GOAL = "Own Goal"
MAX_SUBS_PER_TEAM = 5


#helpers
def _get_match(cur, match_id, lock=False):
    """Return (HomeTeamID, AwayTeamID, MatchDate, LeagueID, SeasonLabel) or raise.

    lock=True uses FOR UPDATE so two users cannot change the same match's
    goals/subs at the same moment (keeps GoalNumber / SubNumber / score safe).
    """
    sql = ("SELECT HomeTeamID, AwayTeamID, MatchDate, LeagueID, SeasonLabel "
           "FROM Match WHERE MatchID = %s")
    cur.execute(sql + (" FOR UPDATE" if lock else ""), (match_id,))
    row = cur.fetchone()
    if row is None:
        raise ValidationError(f"Match {match_id} does not exist.")
    return row


def _check_minute(minute):
    if minute is None or not 0 <= minute <= 130:
        raise ValidationError("Minute must be between 0 and 130.")


def _credited_team(home_id, away_id, scorer_team, goal_type):
    """Team that gets the goal on the scoreboard (own goals count for the opponent)."""
    if goal_type == OWN_GOAL:
        return away_id if scorer_team == home_id else home_id
    return scorer_team


def _change_score(cur, match_id, home_id, credited_team, delta):
    """Add `delta` (+1 / -1) to the home or away score of a match."""
    column = "HomeScore" if credited_team == home_id else "AwayScore"   # fixed names, not user input
    cur.execute(f"UPDATE Match SET {column} = {column} + %s WHERE MatchID = %s", (delta, match_id))


def _score_line(cur, match_id):
    cur.execute("""SELECT h.Name, m.HomeScore, m.AwayScore, a.Name
                   FROM Match m
                   JOIN Team h ON h.TeamID = m.HomeTeamID
                   JOIN Team a ON a.TeamID = m.AwayTeamID
                   WHERE m.MatchID = %s""", (match_id,))
    return cur.fetchone()


#Function 1: Add_Match
def add_match(conn, home_id, away_id, league_id, season, match_date, venue=None):
    """Create a match (score 0-0) plus an empty stats row for each team.

    Returns the new MatchID.
    """
    if home_id == away_id:
        raise ValidationError("The home team and away team must be different.")
    with transaction(conn) as cur:
        cur.execute("SELECT StartDate, EndDate FROM Season WHERE LeagueID = %s AND SeasonLabel = %s",
                    (league_id, season))
        season_row = cur.fetchone()
        if season_row is None:
            raise ValidationError(f"Season {season} does not exist for league {league_id}.")
        for role, team_id in (("Home", home_id), ("Away", away_id)):
            cur.execute("""SELECT 1 FROM Competes_In
                           WHERE TeamID = %s AND LeagueID = %s AND SeasonLabel = %s""",
                        (team_id, league_id, season))
            if cur.fetchone() is None:
                raise ValidationError(
                    f"{role} team {team_id} does not compete in league {league_id}, season {season}.")
        start, end = season_row
        if not start <= match_date <= end:
            raise ValidationError(
                f"Match date {match_date} is outside the season ({start} to {end}).")

        cur.execute("""INSERT INTO Match (LeagueID, SeasonLabel, HomeTeamID, AwayTeamID,
                                          MatchDate, Venue, HomeScore, AwayScore)
                       VALUES (%s, %s, %s, %s, %s, %s, 0, 0) RETURNING MatchID""",
                    (league_id, season, home_id, away_id, match_date, venue))
        match_id = cur.fetchone()[0]
        cur.execute("INSERT INTO TeamMatchStats (MatchID, TeamID) VALUES (%s, %s), (%s, %s)",
                    (match_id, home_id, match_id, away_id))
    return match_id


def add_match_cli(conn):
    banner("Function 1: Add a match")
    league_id = ask_int("League ID", lookup=lambda: lookup.list_leagues(conn))
    season = ask("Season label, e.g. 2025/26")
    home = ask_int("Home team ID", lookup=lambda: lookup.list_teams(conn, league_id))
    away = ask_int("Away team ID", lookup=lambda: lookup.list_teams(conn, league_id))
    match_date = ask_date("Match date")
    venue = ask("Venue", required=False)
    match_id = add_match(conn, home, away, league_id, season, match_date, venue)
    print(f"\nMatch created. The new MatchID is {match_id} (score 0-0).")
    print("Empty team-stat rows were created for both teams. "
          "Next: add lineups (option 2), then goals (option 3).")


#Function 3: Add_Goal
def add_goal(conn, match_id, scorer_id, assister_id, minute, goal_type):
    """Record a goal and update the match score in the same transaction.

    Returns a dict with the new goal number and the updated score.
    """
    if goal_type not in GOAL_TYPES:
        raise ValidationError(f"Goal type must be one of: {', '.join(GOAL_TYPES)}.")
    _check_minute(minute)
    if assister_id is not None and assister_id == scorer_id:
        raise ValidationError("The scorer and the assister cannot be the same player.")
    if goal_type == OWN_GOAL and assister_id is not None:
        raise ValidationError("An own goal cannot have an assister.")

    with transaction(conn) as cur:
        home_id, away_id, _, _, _ = _get_match(cur, match_id, lock=True)

        wanted = [scorer_id] + ([assister_id] if assister_id is not None else [])
        cur.execute(f"SELECT PlayerID, TeamID FROM Lineup WHERE MatchID = %s "
                    f"AND PlayerID IN ({', '.join(['%s'] * len(wanted))})", (match_id, *wanted))
        team_of = dict(cur.fetchall())
        if scorer_id not in team_of:
            raise ValidationError(f"Scorer {scorer_id} is not in the lineup of match {match_id}.")
        if assister_id is not None:
            if assister_id not in team_of:
                raise ValidationError(f"Assister {assister_id} is not in the lineup of match {match_id}.")
            if team_of[assister_id] != team_of[scorer_id]:
                raise ValidationError("The assister must play for the same team as the scorer.")

        cur.execute("SELECT COALESCE(MAX(GoalNumber), 0) + 1 FROM Goal WHERE MatchID = %s", (match_id,))
        goal_number = cur.fetchone()[0]
        cur.execute("""INSERT INTO Goal (MatchID, GoalNumber, Minute, GoalType, ScorerID, AssisterID)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (match_id, goal_number, minute, goal_type, scorer_id, assister_id))

        credited = _credited_team(home_id, away_id, team_of[scorer_id], goal_type)
        _change_score(cur, match_id, home_id, credited, +1)
        home_name, home_score, away_score, away_name = _score_line(cur, match_id)
    return {"goal_number": goal_number, "home": home_name, "away": away_name,
            "home_score": home_score, "away_score": away_score}


def add_goal_cli(conn):
    banner("Function 3: Add a goal")
    match_id = ask_int("Match ID", lookup=lambda: lookup.recent_matches(conn))
    lineup = lambda: lookup.show_lineup(conn, match_id)
    scorer = ask_int("Scorer player ID", lookup=lineup)
    goal_type = ask_choice("Goal type", GOAL_TYPES)
    assister = None
    if goal_type != OWN_GOAL:
        assister = ask_int("Assister player ID", required=False, lookup=lineup)
    minute = ask_int("Minute", lo=0, hi=130)
    result = add_goal(conn, match_id, scorer, assister, minute, goal_type)
    print(f"\nGoal #{result['goal_number']} recorded.")
    print(f"Updated score: {result['home']} {result['home_score']} - "
          f"{result['away_score']} {result['away']}")


#Function 4: Add_Substitution
def add_substitution(conn, match_id, player_out_id, player_in_id, minute):
    """Record a substitution. Returns the new SubNumber."""
    if player_out_id == player_in_id:
        raise ValidationError("The player going off and the player coming on must be different.")
    _check_minute(minute)

    with transaction(conn) as cur:
        _get_match(cur, match_id, lock=True)
        cur.execute("""SELECT PlayerID, TeamID, IsStarter FROM Lineup
                       WHERE MatchID = %s AND PlayerID IN (%s, %s)""",
                    (match_id, player_out_id, player_in_id))
        info = {pid: (team, starter) for pid, team, starter in cur.fetchall()}
        for label, pid in (("Player going off", player_out_id), ("Player coming on", player_in_id)):
            if pid not in info:
                raise ValidationError(f"{label} ({pid}) is not in the lineup of match {match_id}.")
        team_out, out_is_starter = info[player_out_id]
        team_in, in_is_starter = info[player_in_id]
        if team_out != team_in:
            raise ValidationError("Both players must play for the same team.")
        if in_is_starter:
            raise ValidationError("The player coming on must be a bench player, not a starter.")

        # The player coming on must not have been involved in an earlier substitution
        cur.execute("""SELECT COUNT(*) FROM Substitution WHERE MatchID = %s
                       AND (PlayerInID = %s OR PlayerOutID = %s)""",
                    (match_id, player_in_id, player_in_id))
        if cur.fetchone()[0] > 0:
            raise ValidationError("The player coming on has already been involved in a substitution.")

        # The player going off must currently be on the pitch
        cur.execute("SELECT 1 FROM Substitution WHERE MatchID = %s AND PlayerOutID = %s",
                    (match_id, player_out_id))
        if cur.fetchone() is not None:
            raise ValidationError("The player going off has already been substituted.")
        if not out_is_starter:
            cur.execute("SELECT Minute FROM Substitution WHERE MatchID = %s AND PlayerInID = %s",
                        (match_id, player_out_id))
            came_on = cur.fetchone()
            if came_on is None:
                raise ValidationError("The player going off is a bench player who has not come on yet.")
            if minute < came_on[0]:
                raise ValidationError(f"That player only came on in minute {came_on[0]}.")

        # Substitution limit per team
        cur.execute("""SELECT COUNT(*) FROM Substitution s
                       JOIN Lineup l ON l.MatchID = s.MatchID AND l.PlayerID = s.PlayerOutID
                       WHERE s.MatchID = %s AND l.TeamID = %s""", (match_id, team_out))
        if cur.fetchone()[0] >= MAX_SUBS_PER_TEAM:
            raise ValidationError(f"A team can make at most {MAX_SUBS_PER_TEAM} substitutions.")

        cur.execute("SELECT COALESCE(MAX(SubNumber), 0) + 1 FROM Substitution WHERE MatchID = %s",
                    (match_id,))
        sub_number = cur.fetchone()[0]
        cur.execute("""INSERT INTO Substitution (MatchID, SubNumber, Minute, PlayerOutID, PlayerInID)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (match_id, sub_number, minute, player_out_id, player_in_id))
    return sub_number


def add_substitution_cli(conn):
    banner("Function 4: Add a substitution")
    match_id = ask_int("Match ID", lookup=lambda: lookup.recent_matches(conn))
    lineup = lambda: lookup.show_lineup(conn, match_id)
    player_out = ask_int("Player going OFF (ID)", lookup=lineup)
    player_in = ask_int("Player coming ON (ID)", lookup=lineup)
    minute = ask_int("Minute", lo=0, hi=130)
    number = add_substitution(conn, match_id, player_out, player_in, minute)
    print(f"\nSubstitution #{number} recorded for match {match_id}.")


#Function 7: Update_Match
def update_match(conn, match_id, new_date=None, new_venue=None):
    """Change a match's date and/or venue (None = keep the current value).

    The score is NOT changed here; it only changes through Add_Goal / Delete_Goal.
    """
    if new_date is None and new_venue is None:
        raise ValidationError("Nothing to update: enter a new date and/or a new venue.")
    with transaction(conn) as cur:
        _, _, old_date, league_id, season = _get_match(cur, match_id, lock=True)
        if new_date is not None:
            cur.execute("SELECT StartDate, EndDate FROM Season WHERE LeagueID = %s AND SeasonLabel = %s",
                        (league_id, season))
            start, end = cur.fetchone()
            if not start <= new_date <= end:
                raise ValidationError(
                    f"New date {new_date} is outside the season ({start} to {end}).")
        cur.execute("""UPDATE Match SET MatchDate = COALESCE(%s, MatchDate),
                                        Venue = COALESCE(%s, Venue)
                       WHERE MatchID = %s""", (new_date, new_venue, match_id))


def update_match_cli(conn):
    banner("Function 7: Update a match's date / venue")
    match_id = ask_int("Match ID", lookup=lambda: lookup.recent_matches(conn))
    row = fetch_one(conn, "SELECT MatchDate, Venue FROM Match WHERE MatchID = %s", (match_id,))
    if row is None:
        raise ValidationError(f"Match {match_id} does not exist.")
    print(f"  Current date: {row[0]}    Current venue: {row[1] or '-'}")
    new_date = ask_date("New date", required=False)
    new_venue = ask("New venue", required=False)
    update_match(conn, match_id, new_date, new_venue)
    print(f"\nMatch {match_id} updated.")


#Function 9: Delete_Goal
def delete_goal(conn, match_id, goal_number):
    """Delete a goal, take it off the score and renumber the later goals."""
    with transaction(conn) as cur:
        home_id, away_id, _, _, _ = _get_match(cur, match_id, lock=True)
        cur.execute("""SELECT g.GoalType, l.TeamID
                       FROM Goal g
                       JOIN Lineup l ON l.MatchID = g.MatchID AND l.PlayerID = g.ScorerID
                       WHERE g.MatchID = %s AND g.GoalNumber = %s""", (match_id, goal_number))
        row = cur.fetchone()
        if row is None:
            raise ValidationError(f"Match {match_id} has no goal number {goal_number}.")
        goal_type, scorer_team = row

        cur.execute("DELETE FROM Goal WHERE MatchID = %s AND GoalNumber = %s", (match_id, goal_number))
        _change_score(cur, match_id, home_id,
                      _credited_team(home_id, away_id, scorer_team, goal_type), -1)

        # Renumber the later goals ONE AT A TIME in ascending order
        cur.execute("SELECT GoalNumber FROM Goal WHERE MatchID = %s AND GoalNumber > %s "
                    "ORDER BY GoalNumber", (match_id, goal_number))
        for (later,) in cur.fetchall():
            cur.execute("UPDATE Goal SET GoalNumber = %s WHERE MatchID = %s AND GoalNumber = %s",
                        (later - 1, match_id, later))
        home_name, home_score, away_score, away_name = _score_line(cur, match_id)
    return {"home": home_name, "away": away_name,
            "home_score": home_score, "away_score": away_score}


def delete_goal_cli(conn):
    banner("Function 9: Delete a goal")
    match_id = ask_int("Match ID", lookup=lambda: lookup.recent_matches(conn))
    lookup.show_goals(conn, match_id)
    goal_number = ask_int("Goal # to delete", lo=1, lookup=lambda: lookup.show_goals(conn, match_id))
    if not ask_yes_no(f"Delete goal #{goal_number} from match {match_id}?"):
        print("Cancelled. Nothing was deleted.")
        return
    result = delete_goal(conn, match_id, goal_number)
    print("\nGoal deleted and later goals renumbered.")
    print(f"Updated score: {result['home']} {result['home_score']} - "
          f"{result['away_score']} {result['away']}")


#Function 10: Delete_Match
def match_delete_summary(conn, match_id):
    """Header text and the number of related rows that deleting a match removes."""
    header = fetch_one(conn, """
        SELECT h.Name, a.Name, m.MatchDate, m.HomeScore, m.AwayScore
        FROM Match m JOIN Team h ON h.TeamID = m.HomeTeamID
                     JOIN Team a ON a.TeamID = m.AwayTeamID
        WHERE m.MatchID = %s""", (match_id,))
    if header is None:
        raise ValidationError(f"Match {match_id} does not exist.")
    counts = {}
    for label, table in (("Lineup entries", "Lineup"), ("Goals", "Goal"),
                         ("Substitutions", "Substitution"), ("Team stat rows", "TeamMatchStats"),
                         ("Player stat rows", "PlayerMatchStats")):
        counts[label] = fetch_one(conn, f"SELECT COUNT(*) FROM {table} WHERE MatchID = %s",
                                  (match_id,))[0]       # table names come from the fixed list above
    return header, counts


def delete_match(conn, match_id):
    """Delete a match; ON DELETE CASCADE removes everything attached to it."""
    with transaction(conn) as cur:
        cur.execute("DELETE FROM Match WHERE MatchID = %s", (match_id,))
        if cur.rowcount == 0:
            raise ValidationError(f"Match {match_id} does not exist.")


def delete_match_cli(conn):
    banner("Function 10: Delete a match")
    match_id = ask_int("Match ID", lookup=lambda: lookup.recent_matches(conn))
    (home, away, date, hs, as_), counts = match_delete_summary(conn, match_id)
    print(f"\n  {home} {hs} - {as_} {away}  ({date})")
    print("  Deleting this match will also permanently delete:")
    for label, n in counts.items():
        print(f"    - {n} {label.lower()}")
    if not ask_yes_no("Are you sure?"):
        print("Cancelled. Nothing was deleted.")
        return
    delete_match(conn, match_id)
    print(f"\nMatch {match_id} and all of its related records were deleted.")


#Function 11: Search_Matches
def search_matches(conn, team_id=None, start=None, end=None, league_id=None, season=None):
    """Find matches that fit EVERY filter that was given (all filters optional).

    Returns (column_names, rows) ordered by date.
    """
    if start is not None and end is not None and start > end:
        raise ValidationError("The 'from' date must be on or before the 'to' date.")
    conditions, params = [], []
    if team_id is not None:
        conditions.append("(m.HomeTeamID = %s OR m.AwayTeamID = %s)")
        params += [team_id, team_id]
    if start is not None and end is not None:
        conditions.append("m.MatchDate BETWEEN %s AND %s")
        params += [start, end]
    elif start is not None:
        conditions.append("m.MatchDate >= %s")
        params.append(start)
    elif end is not None:
        conditions.append("m.MatchDate <= %s")
        params.append(end)
    if league_id is not None:
        conditions.append("m.LeagueID = %s")
        params.append(league_id)
    if season is not None:
        conditions.append("m.SeasonLabel = %s")
        params.append(season)

    sql = """SELECT m.MatchID AS "Match ID", m.MatchDate AS "Date", h.Name AS "Home Team",
                    CAST(m.HomeScore AS TEXT) || ' - ' || CAST(m.AwayScore AS TEXT) AS "Score",
                    a.Name AS "Away Team", l.Name AS "League", m.SeasonLabel AS "Season"
             FROM Match m
             JOIN Team h ON h.TeamID = m.HomeTeamID
             JOIN Team a ON a.TeamID = m.AwayTeamID
             JOIN League l ON l.LeagueID = m.LeagueID"""
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY m.MatchDate, m.MatchID"
    return fetch_all(conn, sql, params)


def search_matches_cli(conn):
    banner("Function 11: Search matches")
    print("  Every filter is optional - press Enter to skip it.")
    team_id = ask_int("Team ID", required=False, lookup=lambda: lookup.list_teams(conn))
    start = ask_date("From date", required=False)
    end = ask_date("To date", required=False)
    league_id = ask_int("League ID", required=False, lookup=lambda: lookup.list_leagues(conn))
    season = ask("Season label, e.g. 2025/26", required=False)
    columns, rows = search_matches(conn, team_id, start, end, league_id, season)
    print_table(columns, rows, f"{len(rows)} match(es) found")
    if rows:
        print("\nTip: use option 12 with a Match ID to see everything about one match.")


#Function 12: View_Match_Detail
def view_match_detail(conn, match_id):
    """Collect everything about one match as ready-to-print tables.

    Returns a dict with: header (dict), stats, lineups (list of (title, columns, rows)),
    goals and subs (each (columns, rows)).
    """
    head = fetch_one(conn, """
        SELECT m.MatchDate, m.Venue, l.Name, m.SeasonLabel, h.Name, a.Name,
               m.HomeScore, m.AwayScore, m.HomeTeamID, m.AwayTeamID
        FROM Match m
        JOIN League l ON l.LeagueID = m.LeagueID
        JOIN Team h ON h.TeamID = m.HomeTeamID
        JOIN Team a ON a.TeamID = m.AwayTeamID
        WHERE m.MatchID = %s""", (match_id,))
    if head is None:
        raise ValidationError(f"Match {match_id} does not exist.")
    (match_date, venue, league, season, home, away,
     home_score, away_score, home_id, away_id) = head
    names = {home_id: home, away_id: away}

    #team statistics side by side, with a calculated shot accuracy
    _, stat_rows = fetch_all(conn, """
        SELECT TeamID, Possession, Shots, ShotsOnTarget, Corners, xG
        FROM TeamMatchStats WHERE MatchID = %s""", (match_id,))
    by_team = {r[0]: r[1:] for r in stat_rows}

    def stats_for(team_id):
        possession, shots, on_target, corners, xg = by_team.get(team_id, (None,) * 5)
        accuracy = (f"{100.0 * on_target / shots:.1f}%"
                    if shots and on_target is not None else None)
        return [possession, shots, on_target, accuracy, corners, xg]

    labels = ["Possession %", "Shots", "Shots on target", "Shot accuracy", "Corners", "xG"]
    home_vals, away_vals = stats_for(home_id), stats_for(away_id)
    stats = (["Statistic", home, away],
             [[labels[i], home_vals[i], away_vals[i]] for i in range(len(labels))])

    #substitutions (also used to annotate the lineups)
    _, sub_rows = fetch_all(conn, """
        SELECT s.SubNumber, s.Minute, t.Name, po.FirstName || ' ' || po.LastName,
               pi.FirstName || ' ' || pi.LastName, s.PlayerOutID, s.PlayerInID
        FROM Substitution s
        JOIN Lineup l ON l.MatchID = s.MatchID AND l.PlayerID = s.PlayerOutID
        JOIN Team t ON t.TeamID = l.TeamID
        JOIN Person po ON po.PersonID = s.PlayerOutID
        JOIN Person pi ON pi.PersonID = s.PlayerInID
        WHERE s.MatchID = %s ORDER BY s.Minute, s.SubNumber""", (match_id,))
    went_off = {r[5]: r[1] for r in sub_rows}
    came_on = {r[6]: r[1] for r in sub_rows}
    subs = (["Min", "Team", "Player off", "Player on"],
            [[r[1], r[2], r[3], r[4]] for r in sub_rows])

    _, lineup_rows = fetch_all(conn, """
        SELECT l.TeamID, l.IsStarter, l.ShirtNumber, pe.FirstName || ' ' || pe.LastName,
               l.Position, l.PlayerID, COALESCE(ps.YellowCards, 0), COALESCE(ps.RedCards, 0)
        FROM Lineup l
        JOIN Person pe ON pe.PersonID = l.PlayerID
        LEFT JOIN PlayerMatchStats ps ON ps.MatchID = l.MatchID AND ps.PlayerID = l.PlayerID
        WHERE l.MatchID = %s
        ORDER BY l.TeamID, CASE WHEN l.IsStarter THEN 0 ELSE 1 END,
                 CASE l.Position WHEN 'GK' THEN 1 WHEN 'DF' THEN 2 WHEN 'MF' THEN 3 ELSE 4 END,
                 l.ShirtNumber""", (match_id,))
    lineups = []
    for team_id in (home_id, away_id):
        rows = []
        for tid, starter, shirt, name, pos, pid, yellow, red in lineup_rows:
            if tid != team_id:
                continue
            notes = []
            if pid in came_on:
                notes.append(f"on {came_on[pid]}'")
            if pid in went_off:
                notes.append(f"off {went_off[pid]}'")
            if yellow:
                notes.append("2 yellows" if yellow == 2 else "yellow")
            if red:
                notes.append("RED CARD")
            rows.append([shirt, name, pos, "Starter" if starter else "Bench", ", ".join(notes)])
        side = "Home" if team_id == home_id else "Away"
        lineups.append((f"{side} lineup - {names[team_id]}",
                        ["#", "Player", "Pos", "Role", "Notes"], rows))

    _, goal_rows = fetch_all(conn, """
        SELECT g.GoalNumber, g.Minute, g.GoalType, ls.TeamID,
               s.FirstName || ' ' || s.LastName, a.FirstName || ' ' || a.LastName
        FROM Goal g
        JOIN Lineup ls ON ls.MatchID = g.MatchID AND ls.PlayerID = g.ScorerID
        JOIN Person s ON s.PersonID = g.ScorerID
        LEFT JOIN Person a ON a.PersonID = g.AssisterID
        WHERE g.MatchID = %s ORDER BY g.Minute, g.GoalNumber""", (match_id,))
    goals, score = [], {home_id: 0, away_id: 0}
    for number, minute, gtype, scorer_team, scorer, assister in goal_rows:
        credited = _credited_team(home_id, away_id, scorer_team, gtype)
        score[credited] += 1
        goals.append([minute, names[credited], scorer, assister, gtype,
                      f"{score[home_id]} - {score[away_id]}"])
    goals = (["Min", "Team", "Scorer", "Assist", "Type", "Score"], goals)

    return {"header": {"date": match_date, "venue": venue, "league": league, "season": season,
                       "home": home, "away": away, "home_score": home_score,
                       "away_score": away_score},
            "stats": stats, "lineups": lineups, "goals": goals, "subs": subs}


def view_match_detail_cli(conn):
    banner("Function 12: View match detail")
    match_id = ask_int("Match ID", lookup=lambda: lookup.recent_matches(conn))
    d = view_match_detail(conn, match_id)
    h = d["header"]
    print(f"\n{h['home']}  {h['home_score']} - {h['away_score']}  {h['away']}")
    print(f"{h['league']} {h['season']}  |  {h['date']}  |  Venue: {h['venue'] or '-'}")
    print_table(*d["stats"], title="Team statistics")
    for title, columns, rows in d["lineups"]:
        print_table(columns, rows, title)
    print_table(*d["goals"], title="Goals")
    print_table(*d["subs"], title="Substitutions")
