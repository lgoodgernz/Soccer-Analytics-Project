#main file with command line menu
import sys

import psycopg2

import matches
import players
import stats
from db import ValidationError, get_connection

MENU = [
    ("Add / update / delete data", [
        (1, "Add a match", matches.add_match_cli),
        (2, "Add a player to a match lineup", players.add_lineup_entry_cli),
        (3, "Add a goal", matches.add_goal_cli),
        (4, "Add a substitution", matches.add_substitution_cli),
        (5, "Record a player's match stats", players.record_player_stats_cli),
        (6, "Update a team's match stats", stats.update_team_stats_cli),
        (7, "Update a match's date / venue", matches.update_match_cli),
        (8, "Transfer a player to another team", players.transfer_player_cli),
        (9, "Delete a goal", matches.delete_goal_cli),
        (10, "Delete a match", matches.delete_match_cli),
    ]),
    ("Search and view", [
        (11, "Search matches", matches.search_matches_cli),
        (12, "View everything about one match", matches.view_match_detail_cli),
        (13, "Search players", players.search_players_cli),
        (14, "Team season summary", stats.team_season_summary_cli),
    ]),
    ("Analysis", [
        (15, "Player stats summary (goals per 90, shot conversion)", players.player_stats_cli),
        (16, "Compare two teams", stats.compare_teams_cli),
        (17, "Possession / xG vs match outcome", stats.possession_vs_outcome_cli),
    ]),
]


def print_menu():
    print("\n" + "=" * 52)
    print("   SOCCER MATCH ANALYTICS")
    print("=" * 52)
    for title, items in MENU:
        print(f"\n  {title}")
        for number, label, _ in items:
            print(f"    {number:>2}) {label}")
    print("\n     0) Exit")


def database_error_message(error):
    """Readable text for a PostgreSQL error (includes messages raised by triggers)."""
    diag = getattr(error, "diag", None)
    primary = getattr(diag, "message_primary", None) or str(error).strip()
    detail = getattr(diag, "message_detail", None)
    return f"{primary} ({detail})" if detail else primary


def main():
    try:
        conn = get_connection()
    except psycopg2.Error as error:
        print(f"Could not connect to the database: {database_error_message(error)}")
        print("Check the settings in your .env file and that PostgreSQL is running.")
        sys.exit(1)

    actions = {number: action for _, items in MENU for number, _, action in items}
    try:
        while True:
            print_menu()
            choice = input("\nChoose a function number: ").strip()
            if choice == "0":
                break
            if not choice.isdigit() or int(choice) not in actions:
                print("Please enter one of the numbers shown in the menu.")
                continue
            try:
                actions[int(choice)](conn)
            except ValidationError as error:
                print(f"\nCannot do that: {error}")
            except psycopg2.Error as error:
                conn.rollback()
                print(f"\nDatabase error: {database_error_message(error)}")
            except KeyboardInterrupt:
                conn.rollback()
                print("\nCancelled. Nothing was changed.")
            input("\nPress Enter to return to the menu...")
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        conn.close()
        print("Goodbye!")


if __name__ == "__main__":
    main()
