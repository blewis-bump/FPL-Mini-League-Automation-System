#!/usr/bin/env python3
"""
export.py - runs every feature and sends all the results to Google Sheets.

How to run it:
    python export.py 912144 --sheet YOUR_SHEET_ID

You can also set the sheet ID once per terminal instead of typing --sheet:
    $env:FPL_SHEET_ID = "YOUR_SHEET_ID"
    python export.py 912144

Menu option 11 uses the export_to_sheets() function below.
"""

import argparse
import os
from datetime import datetime, timezone

import pandas as pd

import fpl_api              # gets data from FPL
import fpl_stats as stats   # turns data into tables
import sheets               # writes tables to Google Sheets


# ---------------------------------------------------------------------------
# Part 1: build every table
# ---------------------------------------------------------------------------

def collect_tables(league_name, standings_df, bootstrap):
    """
    Fetch the data once and run every feature on it.
    Returns a dictionary:  tab name -> table (DataFrame)
    The order of the dictionary is the order the tabs appear in the sheet.
    """
    tables = {}

    # Step 1: which gameweeks are we working with?
    latest = fpl_api.latest_finished_gameweek(bootstrap)   # e.g. 17, or None before the season
    upcoming_gw = fpl_api.next_gameweek(bootstrap)          # e.g. 18, or None after the season

    # Step 2: an "Info" tab so readers know what the data is
    tables["Info"] = pd.DataFrame(
        {
            "item": [
                "League",
                "Latest finished gameweek",
                "Next gameweek",
                "Last updated (UTC)",
            ],
            "value": [
                league_name,
                latest if latest else "none yet",
                upcoming_gw if upcoming_gw else "season over",
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
            ],
        }
    )

    # Step 3: the league table we already loaded
    tables["Standings"] = standings_df

    # Step 4: team features (they only need the fixtures)
    fixtures_df = fpl_api.fetch_fixtures()
    form_df = stats.team_form(bootstrap, fixtures_df)

    if form_df.empty:
        tables["Team Form"] = form_df
    else:
        tables["Team Form"] = stats.strongest_attacks(form_df)

    if upcoming_gw is not None:
        matchups_df = stats.next_gameweek_matchups(bootstrap, fixtures_df, form_df, upcoming_gw)
        tables["Attacking Matchups"] = stats.best_attacking_matchups(matchups_df)
        tables["Clean Sheet Chances"] = stats.best_clean_sheet_matchups(matchups_df)

    # Step 5: manager features (they need at least one finished gameweek)
    if latest is not None:
        # 5a. fetch each kind of data once, then share it between the features
        history_df = fpl_api.build_league_history(standings_df)        # every manager, every gameweek
        chips_df = fpl_api.build_league_chips(standings_df)            # chips each manager has played
        live_df = fpl_api.fetch_gameweek_live(latest)                  # every player's points this gameweek
        picks_df = fpl_api.build_league_picks(standings_df, latest)    # every manager's 15 players

        # 5b. run the features
        roll_of_honour, hall_of_fame = stats.hall_of_fame(history_df, latest)
        captains = stats.captain_report(bootstrap, picks_df, live_df)
        bench_wasted, bench_hauls = stats.bench_points_wasted(history_df, chips_df, latest)

        # 5c. one tab per table
        tables["Manager of the Week"] = stats.manager_of_the_week(history_df, latest)
        tables["Player of the Week"] = stats.player_of_the_week(bootstrap, live_df)
        tables["Hall of Fame"] = hall_of_fame
        tables["Roll of Honour"] = roll_of_honour
        tables["Captain Points"] = stats.captain_points_table(captains)
        tables["Captain Regret"] = stats.captain_regret_table(captains)
        tables["Bench Points Wasted"] = bench_wasted
        tables["Biggest Bench Hauls"] = bench_hauls

    return tables


# ---------------------------------------------------------------------------
# Part 2: send the tables to Google Sheets
# ---------------------------------------------------------------------------

def export_to_sheets(league_name, standings_df, bootstrap, sheet_id):
    """Build every table and write each one to its own tab. Returns how many tabs were written."""
    tables = collect_tables(league_name, standings_df, bootstrap)

    spreadsheet = sheets.connect(sheet_id)     # sign in with service_account.json and open the sheet
    sheets.write_tables(spreadsheet, tables)   # clear each tab and write its table

    return len(tables)


# ---------------------------------------------------------------------------
# Part 3: run from the command line
# This part runs only when you type "python export.py ...".
# When menu.py imports this file, it is skipped.
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # read the league ID and sheet ID from the command
    parser = argparse.ArgumentParser(description="Export FPL league stats to Google Sheets.")
    parser.add_argument(
        "league_id",
        type=int,
        help="League ID (the number in the league's URL)",
    )
    parser.add_argument(
        "--sheet",
        default=os.environ.get("FPL_SHEET_ID"),
        help="Google Sheet ID (or set the FPL_SHEET_ID environment variable)",
    )
    args = parser.parse_args()

    if not args.sheet:
        parser.error("give the sheet ID with --sheet or the FPL_SHEET_ID environment variable")

    print("Loading league...")
    league_name, standings_df = fpl_api.fetch_league_standings(args.league_id)
    bootstrap = fpl_api.fetch_bootstrap()

    print("Collecting every table (this makes many requests, please wait)...")
    count = export_to_sheets(league_name, standings_df, bootstrap, args.sheet)

    print(f"Done: {count} tabs updated in Google Sheets.")