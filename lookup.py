# Lookup lists that help the user find the IDs they need.

from db import fetch_all
from ui import ask, print_table


def list_leagues(conn):
    cols, rows = fetch_all(conn, """
        SELECT l.LeagueID AS "League ID", l.Name AS "League", s.SeasonLabel AS "Season",
               s.StartDate AS "Starts", s.EndDate AS "Ends"
        FROM League l JOIN Season s ON s.LeagueID = l.LeagueID
        ORDER BY l.LeagueID, s.StartDate""")
    print_table(cols, rows, "Leagues and seasons")


def list_teams(conn, league_id=None):
    """All teams, or only the teams that ever competed in `league_id`."""
    sql = """SELECT DISTINCT t.TeamID AS "Team ID", t.Name AS "Team", t.City AS "City"
             FROM Team t"""
    params = ()
    if league_id is not None:
        sql += " JOIN Competes_In c ON c.TeamID = t.TeamID WHERE c.LeagueID = %s"
        params = (league_id,)
    cols, rows = fetch_all(conn, sql + " ORDER BY 2", params)
    print_table(cols, rows, "Teams")


def recent_matches(conn, limit=15):
    cols, rows = fetch_all(conn, """
        SELECT m.MatchID AS "Match ID", m.MatchDate AS "Date", h.Name AS "Home",
               CAST(m.HomeScore AS TEXT) || '-' || CAST(m.AwayScore AS TEXT) AS "Score",
               a.Name AS "Away", m.SeasonLabel AS "Season"
        FROM Match m
        JOIN Team h ON h.TeamID = m.HomeTeamID
        JOIN Team a ON a.TeamID = m.AwayTeamID
        ORDER BY m.MatchDate DESC, m.MatchID DESC
        LIMIT %s""", (limit,))
    print_table(cols, rows, f"The {limit} most recent matches (use option 11 to search all)")


def match_teams(conn, match_id):
    cols, rows = fetch_all(conn, """
        SELECT t.TeamID AS "Team ID", t.Name AS "Team",
               CASE WHEN t.TeamID = m.HomeTeamID THEN 'Home' ELSE 'Away' END AS "Side"
        FROM Match m JOIN Team t ON t.TeamID IN (m.HomeTeamID, m.AwayTeamID)
        WHERE m.MatchID = %s ORDER BY 3""", (match_id,))
    print_table(cols, rows, f"Teams in match {match_id}")


def show_lineup(conn, match_id):
    cols, rows = fetch_all(conn, """
        SELECT p.FirstName || ' ' || p.LastName AS "Player", l.PlayerID AS "Player ID",
               t.Name AS "Team", l.Position AS "Pos", l.IsStarter AS "Starter",
               l.ShirtNumber AS "Shirt"
        FROM Lineup l
        JOIN Person p ON p.PersonID = l.PlayerID
        JOIN Team t ON t.TeamID = l.TeamID
        WHERE l.MatchID = %s
        ORDER BY t.Name, l.IsStarter DESC, l.ShirtNumber""", (match_id,))
    print_table(cols, rows, f"Lineup for match {match_id}")


def show_goals(conn, match_id):
    cols, rows = fetch_all(conn, """
        SELECT g.GoalNumber AS "Goal #", g.Minute AS "Min", g.GoalType AS "Type",
               s.FirstName || ' ' || s.LastName AS "Scorer",
               a.FirstName || ' ' || a.LastName AS "Assist"
        FROM Goal g
        JOIN Person s ON s.PersonID = g.ScorerID
        LEFT JOIN Person a ON a.PersonID = g.AssisterID
        WHERE g.MatchID = %s ORDER BY g.GoalNumber""", (match_id,))
    print_table(cols, rows, f"Goals in match {match_id}")


def team_squad(conn, team_id):
    cols, rows = fetch_all(conn, """
        SELECT pe.FirstName || ' ' || pe.LastName AS "Player", pf.PlayerID AS "Player ID",
               MIN(pp.Position) AS "Position"
        FROM Plays_For pf
        JOIN Person pe ON pe.PersonID = pf.PlayerID
        LEFT JOIN PlayerPosition pp ON pp.PersonID = pf.PlayerID
        WHERE pf.TeamID = %s AND pf.EndDate IS NULL
        GROUP BY pe.FirstName, pe.LastName, pf.PlayerID
        ORDER BY 3, 1""", (team_id,))
    print_table(cols, rows, f"Current squad of team {team_id}")


def find_players(conn):
    """Prompt for part of a name and list matching players."""
    text = ask("  Part of the player's first or last name")
    pattern = f"%{text.lower()}%"
    cols, rows = fetch_all(conn, """
        SELECT pe.PersonID AS "Player ID", pe.FirstName || ' ' || pe.LastName AS "Player",
               t.Name AS "Current team"
        FROM Player p
        JOIN Person pe ON pe.PersonID = p.PersonID
        LEFT JOIN Plays_For pf ON pf.PlayerID = p.PersonID AND pf.EndDate IS NULL
        LEFT JOIN Team t ON t.TeamID = pf.TeamID
        WHERE LOWER(pe.FirstName) LIKE %s OR LOWER(pe.LastName) LIKE %s
        ORDER BY pe.LastName, pe.FirstName
        LIMIT 25""", (pattern, pattern))
    print_table(cols, rows, "Matching players (max 25)")
