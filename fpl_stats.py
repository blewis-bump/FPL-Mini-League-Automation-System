"""
The features. Every function here takes tables in and returns tables out.
No internet requests and no printing, so the same functions can feed a dashboard later.
"""

import pandas as pd


def sort_by_weekly(df):
    """Returns a copy of the standings sorted by this gameweek's points, highest first."""
    return df.sort_values(by="weekly_total", ascending=False).reset_index(drop=True)


def manager_of_the_week(history_df, gameweek):
    """The manager(s) with the highest net score in a gameweek. Ties return several rows."""
    week = history_df[history_df["gameweek"] == gameweek]
    if week.empty:
        return week
    best = week["net_points"].max()
    winners = week[week["net_points"] == best]
    return winners[["gameweek", "Manager", "Team", "points", "transfer_cost", "net_points"]]


def player_of_the_week(bootstrap, live_df):
    """
    The footballer(s) with the most FPL points in a gameweek. Ties return several rows.
    live_df is the table from fpl_api.fetch_gameweek_live() for that gameweek.
    """
    players = pd.DataFrame(bootstrap["elements"])[["id", "web_name", "team", "element_type"]]
    teams = pd.DataFrame(bootstrap["teams"])[["id", "name"]].rename(
        columns={"id": "team", "name": "club"}
    )
    positions = pd.DataFrame(bootstrap["element_types"])[["id", "singular_name_short"]].rename(
        columns={"id": "element_type", "singular_name_short": "position"}
    )

    best = live_df["points"].max()
    top = live_df[live_df["points"] == best]

    top = (
        top.merge(players, on="id", how="left")
        .merge(teams, on="team", how="left")
        .merge(positions, on="element_type", how="left")
    )
    return top[["web_name", "club", "position", "points", "goals", "assists", "bonus", "minutes"]]


def hall_of_fame(history_df, up_to_gameweek):
    """
    Returns two tables:
      roll_of_honour: the manager of the week for every finished gameweek
      leaderboard:    how many weeks each manager has won
    A tie counts as a win for everyone tied.
    """
    finished = history_df[history_df["gameweek"] <= up_to_gameweek].copy()

    # best score in each gameweek, written onto every row of that gameweek
    finished["week_best"] = finished.groupby("gameweek")["net_points"].transform("max")
    winners = finished[finished["net_points"] == finished["week_best"]]

    roll_of_honour = winners[["gameweek", "Manager", "Team", "net_points"]].sort_values("gameweek")

    leaderboard = (
        winners.groupby(["Manager", "Team"])
        .agg(
            wins=("gameweek", "count"),
            best_winning_score=("net_points", "max"),
            gameweeks_won=("gameweek", lambda gws: ", ".join(str(g) for g in sorted(gws))),
        )
        .reset_index()
        .sort_values(["wins", "best_winning_score"], ascending=False)
    )
    return roll_of_honour, leaderboard


def team_form(bootstrap, fixtures_df, last_n=5):
    """
    Attack and defence numbers for every club, per game:
      season: all finished matches
      form:   only the club's last `last_n` finished matches
    fixtures_df is the table from fpl_api.fetch_fixtures().
    """
    played = fixtures_df[fixtures_df["finished"] == True]
    if played.empty:
        return pd.DataFrame()

    # each match becomes two rows, one from each club's point of view
    home = played.rename(
        columns={"home_team": "team", "home_score": "scored", "away_score": "conceded"}
    )
    away = played.rename(
        columns={"away_team": "team", "away_score": "scored", "home_score": "conceded"}
    )
    matches = pd.concat([home, away])[["gameweek", "team", "scored", "conceded"]]
    matches["clean_sheet"] = matches["conceded"] == 0

    season = matches.groupby("team").agg(
        games=("scored", "count"),
        scored_pg=("scored", "mean"),
        conceded_pg=("conceded", "mean"),
        clean_sheets=("clean_sheet", "sum"),
    )

    recent = matches.sort_values("gameweek").groupby("team").tail(last_n)
    form = recent.groupby("team").agg(
        form_scored_pg=("scored", "mean"),
        form_conceded_pg=("conceded", "mean"),
    )

    teams = pd.DataFrame(bootstrap["teams"])[["id", "name"]].rename(
        columns={"id": "team", "name": "club"}
    )

    table = season.join(form).reset_index().merge(teams, on="team", how="left")
    table = table.round(2)
    return table[
        ["club", "games", "scored_pg", "conceded_pg", "clean_sheets",
         "form_scored_pg", "form_conceded_pg"]
    ]


def strongest_attacks(team_form_df):
    """Clubs sorted by goals scored per game in recent form, highest first."""
    return team_form_df.sort_values(
        by=["form_scored_pg", "scored_pg"], ascending=False
    ).reset_index(drop=True)


def strongest_defences(team_form_df):
    """Clubs sorted by goals conceded per game in recent form, lowest first."""
    return team_form_df.sort_values(
        by=["form_conceded_pg", "conceded_pg"], ascending=True
    ).reset_index(drop=True)


def next_gameweek_matchups(bootstrap, fixtures_df, team_form_df, gameweek):
    """
    Every club's match in `gameweek`, with its own form and its opponent's form side by side.
    Each fixture becomes two rows, so both clubs get scored:
      attack_score: club's goals scored + opponent's goals conceded (higher = better chance to score)
      cs_score:     club's goals conceded + opponent's goals scored (lower = better clean sheet chance)
    team_form_df is the table from team_form().
    """
    upcoming = fixtures_df[fixtures_df["gameweek"] == gameweek]
    if upcoming.empty or team_form_df.empty:
        return pd.DataFrame()

    names = pd.DataFrame(bootstrap["teams"]).set_index("id")["name"]

    home = pd.DataFrame(
        {"club": upcoming["home_team"].map(names), "venue": "H",
         "opponent": upcoming["away_team"].map(names)}
    )
    away = pd.DataFrame(
        {"club": upcoming["away_team"].map(names), "venue": "A",
         "opponent": upcoming["home_team"].map(names)}
    )
    matchups = pd.concat([home, away])

    own = team_form_df[["club", "form_scored_pg", "form_conceded_pg"]]
    opponent = own.rename(
        columns={
            "club": "opponent",
            "form_scored_pg": "opp_form_scored_pg",
            "form_conceded_pg": "opp_form_conceded_pg",
        }
    )
    matchups = matchups.merge(own, on="club", how="left").merge(opponent, on="opponent", how="left")

    matchups["attack_score"] = matchups["form_scored_pg"] + matchups["opp_form_conceded_pg"]
    matchups["cs_score"] = matchups["form_conceded_pg"] + matchups["opp_form_scored_pg"]
    return matchups.round(2)


def best_attacking_matchups(matchups_df, top=5):
    """The clubs most likely to score this gameweek, highest attack_score first."""
    if matchups_df.empty:
        return matchups_df
    best = matchups_df.sort_values(by="attack_score", ascending=False).head(top)
    return best[["club", "venue", "opponent", "form_scored_pg", "opp_form_conceded_pg", "attack_score"]]


def best_clean_sheet_matchups(matchups_df, top=5):
    """The clubs most likely to keep a clean sheet this gameweek, lowest cs_score first."""
    if matchups_df.empty:
        return matchups_df
    best = matchups_df.sort_values(by="cs_score", ascending=True).head(top)
    return best[["club", "venue", "opponent", "form_conceded_pg", "opp_form_scored_pg", "cs_score"]]


def captain_report(bootstrap, picks_df, live_df):
    """
    One row per manager for one gameweek:
      captain_points: what the captain earned with the armband (points x 2, or x 3 with triple captain)
      regret:         extra points the best starting XI player would have earned as captain
    If the captain didn't play and the vice-captain did, the vice-captain counts as captain.
    picks_df is from fpl_api.build_league_picks(), live_df from fpl_api.fetch_gameweek_live().
    """
    if picks_df.empty:
        return pd.DataFrame()

    names = pd.DataFrame(bootstrap["elements"]).set_index("id")["web_name"]
    live = live_df.set_index("id")

    picks = picks_df.copy()
    picks["player"] = picks["element"].map(names)
    picks["raw_points"] = picks["element"].map(live["points"]).fillna(0).astype(int)
    picks["minutes"] = picks["element"].map(live["minutes"]).fillna(0).astype(int)

    rows = []
    for (manager, team), squad in picks.groupby(["Manager", "Team"], sort=False):
        chip = squad["active_chip"].iloc[0]
        if pd.isna(chip):  # no chip played (pandas turns None into NaN)
            chip = ""
        multiplier = 3 if chip == "3xc" else 2

        captain = squad[squad["is_captain"]].iloc[0]
        vice = squad[squad["is_vice_captain"]].iloc[0]
        armband = captain
        captain_name = captain["player"]
        if captain["minutes"] == 0 and vice["minutes"] > 0:
            armband = vice
            captain_name = f"{vice['player']} (VC)"

        # only the starting XI can wear the armband
        starters = squad[squad["slot"] <= 11]
        best = starters.loc[starters["raw_points"].idxmax()]

        rows.append(
            {
                "Manager": manager,
                "Team": team,
                "chip": chip,
                "captain": captain_name,
                "captain_raw": armband["raw_points"],
                "captain_points": armband["raw_points"] * multiplier,
                "best_pick": best["player"],
                "best_raw": best["raw_points"],
                # the armband adds (multiplier - 1) x points on top of the normal score
                "regret": (best["raw_points"] - armband["raw_points"]) * (multiplier - 1),
            }
        )
    return pd.DataFrame(rows)


def captain_points_table(captain_df):
    """Managers sorted by captain points, highest first."""
    if captain_df.empty:
        return captain_df
    table = captain_df.sort_values(by="captain_points", ascending=False)
    return table[["Manager", "Team", "chip", "captain", "captain_raw", "captain_points"]]


def captain_regret_table(captain_df):
    """Managers sorted by captain regret, biggest regret first."""
    if captain_df.empty:
        return captain_df
    table = captain_df.sort_values(by="regret", ascending=False)
    return table[["Manager", "Team", "captain", "captain_raw", "best_pick", "best_raw", "regret"]]


def bench_points_wasted(history_df, chips_df, up_to_gameweek):
    """
    Returns two tables:
      leaderboard: each manager's bench points wasted this season, highest first
      worst_weeks: the five biggest single-week bench hauls in the league
    Bench Boost weeks are left out, because the bench points counted that week.
    history_df is from fpl_api.build_league_history(), chips_df from fpl_api.build_league_chips().
    """
    weeks = history_df[history_df["gameweek"] <= up_to_gameweek].copy()

    bench_boosts = chips_df[chips_df["chip"] == "bboost"][["gameweek", "Manager"]]
    bench_boosts = bench_boosts.assign(bench_boost=True)
    weeks = weeks.merge(bench_boosts, on=["gameweek", "Manager"], how="left")
    weeks = weeks[weeks["bench_boost"] != True]

    if weeks.empty:
        return pd.DataFrame(), pd.DataFrame()

    worst_row = weeks.loc[weeks.groupby("Manager")["bench_points"].idxmax()]
    worst_row = worst_row.assign(
        worst_week=worst_row["gameweek"].astype(str).radd("GW")
        + " (" + worst_row["bench_points"].astype(str) + ")"
    )[["Manager", "worst_week"]]

    leaderboard = (
        weeks.groupby(["Manager", "Team"])
        .agg(
            bench_points_wasted=("bench_points", "sum"),
            per_gameweek=("bench_points", "mean"),
        )
        .reset_index()
        .merge(worst_row, on="Manager", how="left")
        .sort_values("bench_points_wasted", ascending=False)
        .round(2)
    )

    worst_weeks = weeks.sort_values("bench_points", ascending=False).head(5)[
        ["gameweek", "Manager", "Team", "bench_points"]
    ]
    return leaderboard, worst_weeks