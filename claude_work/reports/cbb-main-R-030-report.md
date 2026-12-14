# cbb-main-R-030 report: content marts from validated data, rules in config, lineage guard

Request R-030 (with R-031). Requirements FR-36, FR-37, AG-02, DQ-04. API calls: 0.

## Config (task 1): `content:` in `include/cbb/config.yaml`
```
content:
  include_non_d1: false            # R-031 default
  standout: {min_points_z: 2.5, min_minutes: 20, min_prior_games: 3, window_days: 7}
  upset: {min_spread: 3.0}
  leaders: {top_n: 10, min_games_share: 0.6, min_ts_attempts: 100}
  upcoming: {days: 7}
  weekend_slate: {top_n: 10}
  matchup_score: {w_strength: 0.5, w_closeness: 0.3, w_ranked: 0.2, spread_cap: 15}
  polls: [AP Top 25, Coaches Poll]
```
dbt reads it as var `content` in `dbt_project.yml`; `test_dbt_project_agrees_with_config_yaml` now compares the whole block (and `z_min_prior_games` with `standout.min_prior_games`). Staged break: `min_points_z` 2.5 -> 2.0 in `dbt_project.yml` went RED in that test; restored. Exhibitions are always excluded (DQ-04). A non-D1 opponent is excluded from leaders, standouts (player games and upsets) and from the as-of averages by the one switch `include_non_d1`.

## matchup_score, in one sentence
100 x (0.5 x strength + 0.3 x closeness + 0.2 x ranked): strength is the two teams' adjusted net ratings as percentiles among all teams this season (averaged), closeness is 1 minus the consensus spread over 15 points (0 when there is no line), and ranked is the share of the two teams in the current AP or Coaches top 25.

## Marts, grain and rows (run 2026-12-14, today = 2026-12-14 in US/Eastern)
Content marts read only `mart_validated_games`, two new validated fact marts (`mart_validated_player_games` 178,608 rows, `mart_validated_team_games` 17,190 rows: the facts minus quarantined games, with game kind, opponent and D1 flags), dimensions and reference staging. `int_player_games_z_scored` now reads the validated lines, so quarantined games no longer feed a player's average (the unit test was updated and passes).

| Mart | Grain (unique-tested) | Rows |
|---|---|---|
| `mart_upcoming_games` | one scheduled, validated, non-exhibition game in the next 7 days | 300 |
| `mart_weekend_slate` | one game of the top 10 for Fri 12-18 to Sun 12-20 | 10 |
| `mart_stat_leaders` | category x `leader_rank` (also category x athlete) | 50 |
| `mart_standout_games` | `candidate_id`: 153 `player_game` + 34 `team_upset` (12-08 to 12-13) | 187 |
| `mart_ranking_movers` | season x poll x team, latest poll vs the one before | 55 |
| `dim_ranking_calendar` | one published poll per provider per season (FR-37) | 53 |

FR-37: `ranking_week_start` is the Monday of the poll's week. Holiday week: the data has one. The 2026 AP poll of 2026-01-05 pairs with 2025-12-22, 14 days earlier (`days_since_prev_poll` 14); the singular test `dq_ranking_holiday_gap_is_explicit` checks it on the real calendar and the unit test `ranking_moves_across_a_holiday_gap_entered_dropped_and_moved` covers a team moving up, one entering and one dropping out across that gap. AP and Coaches also publish on different dates and with different week numbers in the 2026 season (week 1: AP 2025-10-13, Coaches 2025-10-22), so each provider is compared with its own previous poll.

## The real output (task 4)
**mart_upcoming_games**, top 10 by `matchup_score` (ranks shown away/home; net = adjusted net rating away/home):
| Date | Tip (ET) | Game | AP | Coaches | Net | Spread | Total | Books | Watch | Score |
|---|---|---|---|---|---|---|---|---|---|---|
| 12-20 | 15:00 | Virginia @ UConn | 11/20 | 10/18 | 24.8/24.0 | - | - | 0 | ESPN | 68.1 |
| 12-14 | 22:00 | Arizona State @ Oregon State | -/- | -/- | 10.1/13.2 | -1.3 | 154.3 | 2 | CBSSN | 67.3 |
| 12-20 | 19:30 | Illinois @ Missouri | 2/- | 2/- | 43.5/15.7 | - | - | 0 | ESPN2 | 57.3 |
| 12-19 | 19:00 | NC State @ Ole Miss | -/21 | -/23 | 16.6/24.1 | - | - | 0 | ESPNU | 56.6 |
| 12-20 | 13:00 | Houston @ Florida State | 1/- | 1/- | 30.9/15.0 | - | - | 0 | ESPN2 | 56.4 |
| 12-18 | 17:30 | Missouri @ Indiana | -/15 | -/14 | 15.7/23.9 | - | - | 0 | FS1 | 56.2 |
| 12-19 | 17:00 | Gonzaga @ Michigan State | -/4 | -/4 | 20.3/18.1 | - | - | 0 | CBS | 56.1 |
| 12-19 | 20:30 | DePaul @ St. John's | -/7 | -/9 | 16.3/22.9 | - | - | 0 | Peacock | 56.1 |
| 12-14 | 21:00 | Santa Clara @ McNeese | -/- | -/- | 6.8/5.2 | 4.5 | 153.5 | 2 | BallerTV | 56.0 |
| 12-19 | 22:00 | BYU @ San Diego State | 19/- | 21/- | 20.2/17.8 | - | - | 0 | USA Net | 55.9 |

**mart_weekend_slate** (12-18 to 12-20), ranks 1 to 10: Virginia @ UConn 68.1 (ESPN); Illinois @ Missouri 57.3 (ESPN2); NC State @ Ole Miss 56.6 (ESPNU); Houston @ Florida State 56.4 (ESPN2); Missouri @ Indiana 56.2 (FS1); DePaul @ St. John's 56.1 (Peacock); Gonzaga @ Michigan State 56.1 (CBS); BYU @ San Diego State 55.9 (USA Net); Ohio State @ Kansas 55.7 (CBS); Arkansas @ Arizona 55.5 (ESPN).

**mart_stat_leaders**, top 2 of each of the 5 categories (games / team games; value per game, true shooting as a share):
| Category | 1 | 2 |
|---|---|---|
| points | Jake Hall, New Mexico, 9/9, 27.3 | Dior Johnson, UCF, 11/11, 27.0 |
| rebounds | Demetrius Lilley, Binghamton, 9/10, 13.9 | Jaquay Randolph, Portland State, 9/9, 12.4 |
| assists | Jeremy Fears Jr., Michigan State, 11/11, 9.0 | Brock Harding, TCU, 11/11, 8.8 |
| threes made | Jaden Jackson, Georgia State, 11/11, 4.09 | Paul McNeil Jr., NC State, 11/11, 4.09 |
| true shooting | J.P. Estrella, Michigan, 12/12, .781 | Dallin Hall, Utah State, 11/11, .777 |

**mart_standout_games**, top 10 player games by z (points, minutes, average and spread before the game, earlier games):
| Date | Player | Team vs | Pts | Min | Avg | SD | Prior | z |
|---|---|---|---|---|---|---|---|---|
| 12-10 | Bradley Floyd | Austin Peay vs Air Force | 14 | 31 | 3.67 | 1.03 | 6 | 10.01 |
| 12-08 | Makhai Valentine | George Mason vs Morgan State | 30 | 27 | 6.56 | 2.92 | 9 | 8.03 |
| 12-10 | Devin Dinkins | Delaware vs William & Mary | 13 | 25 | 1.00 | 1.51 | 8 | 7.94 |
| 12-11 | Robert Jurkovic | NC State vs UNC Greensboro | 10 | 20 | 1.00 | 1.15 | 4 | 7.79 |
| 12-08 | Theo Pierre-Justin | DePaul vs Maine | 19 | 23 | 1.67 | 2.25 | 6 | 7.70 |
| 12-12 | De'Undrae Perteete Jr. | UC Riverside vs California | 16 | 31 | 2.43 | 1.81 | 7 | 7.49 |
| 12-12 | Keyshawn Hall | St. John's vs Alabama | 40 | 38 | 18.09 | 3.42 | 11 | 6.41 |
| 12-12 | Daye Kaba | Wagner vs UMBC | 16 | 26 | 6.33 | 1.53 | 3 | 6.33 |
| 12-11 | Harry Bates | Denver vs UTSA | 19 | 33 | 3.30 | 2.58 | 10 | 6.08 |
| 12-12 | Terrick Smith | Kentucky Christian vs Marshall | 12 | 28 | 2.00 | 1.73 | 3 | 5.77 |

Top 10 team upsets (underdog, favourite, consensus spread, score): California Baptist over Utah 13.5, 80-77 (12-09); Central Arkansas over Colorado 11.25, 72-70; LSU over Houston 10.5, 76-63; Stonehill over UMass Lowell 9.5, 72-66; Weber State over Washington State 8.5, 76-75; North Florida over South Dakota 7.5, 89-82; Belmont over UAB 7.25, 68-62; Rutgers over Michigan 7.25, 83-73; USC over Texas Tech 6.75, 69-63; Long Island University over Princeton 6.5, 84-83.

**mart_ranking_movers** (latest polls, 2026-12-07 against 2026-11-30, 7 days), biggest AP moves: Louisville 7 -> 18 (-11); Virginia 2 -> 11 (-9); St. John's 15 -> 7 (+8); Duke 13 -> 6 (+7); Arizona 6 -> 13 (-7). AP: 15 up, 7 down, 2 unchanged, 1 entered, 1 dropped out; Coaches: 13 up, 7 down, 3 unchanged, 3 entered, 3 dropped out.

**Hand checks.**
- Keyshawn Hall (St. John's, 12-12): his 11 earlier games this season scored 26, 13, 17, 18, 20, 17, 17, 16, 15, 20, 20 (from `mart_validated_player_games`): mean 18.09, standard deviation 3.42; 40 points gives z = (40 - 18.09) / 3.42 = 6.41, as in the mart.
- Makhai Valentine (George Mason, 12-08): average 6.56, sd 2.92 over 9 earlier games; 30 points gives z = (30 - 6.56) / 2.92 = 8.03.
- Upset: California Baptist at Utah, game 375749, 12-09. Both books (Bovada, Draft Kings) had spread -13.5 (negative = home favoured: the home team won 4,198 of the 5,507 final games with a negative spread), so the consensus is Utah by 13.5; Cal Baptist won 80-77.

## Lineage guard (task 3)
`tests/test_content_lineage.py` reads `dbt/target/manifest.json`. Allowed parents are named in the file (the three `mart_validated_*`, `dim_team`, `dim_team_season`, `dim_ranking_calendar`, `int_player_games_z_scored`, `int_ranking_moves`, and the staging models for rankings, ratings, broadcasts and teams, plus other content models); it also walks upstream and fails on any `fct_*` or `quarantine_games` reached without passing through a `mart_validated_*` model. Staged break: `mart_stat_leaders` reading `fct_player_game` directly. **RED: `test_content_marts_reach_facts_only_through_mart_validated_games`** (`mart_stat_leaders depends on fct_player_game without passing through mart_validated_*`, and `... reads fct_player_game directly`); restored. A second test, `test_the_guard_flags_a_content_mart_reading_a_fact_and_passes_a_validated_one`, checks the checker on a synthetic manifest, including a fact reached through an intermediate model.

## Build and tests (task 5)
- `dbt build --exclude-resource-type test`: PASS=39 ERROR=0 (includes the 3 unit tests: box-score delta, z-score, ranking moves across a holiday gap).
- `dbt test --exclude-resource-type unit_test`: **PASS=72 WARN=4 ERROR=0** (the same 4 known warnings: box-score sums 14 + 14, final without box score 3, implausible score 1).
- `pytest -q`: **111 passed**.
- Next scheduled `cbb_daily` run builds the new models: they are in the project, `dbt parse` and `dbt build` ran clean with no compile errors, and the DAG and `dbt_run.py` did not change. No `airflow dags test` (0 API calls).

## cbb_daily
Not paused at any point. Finished about 10:10 AM Pacific, well before 3:45 PM.

## Findings (said plainly)
1. **Standouts are too many and too noisy: 187 candidates in six days (153 player games, 34 upsets).** The z-score against a short history rewards bench players with tiny spreads: Bradley Floyd averaged 3.67 points (sd 1.03) and scored 14 for z 10.0; Devin Dinkins averaged 1.0. The rule is as specified (z >= 2.5, 20 minutes, 3 earlier games) and arithmetically right, but a human would not call 14 points a standout. The useful standouts (Keyshawn Hall, 40 points against 18) are mixed in. For Marc to decide: a floor on points (for example 15 or more), a larger prior-games minimum, or a cap on rows.
2. **Only 11 of the 300 upcoming games have a consensus line (n_books > 0).** The sportsbooks post lines a day or two before tip-off, so the closeness part of `matchup_score` is zero for nearly everything, including the whole weekend slate; the slate is ranked by team strength and polls alone. The score will sharpen on game day.
3. **Stat leaders needed a Division I team filter.** The first run had players from schools outside `teams` with one game on top (T.J. Oliver 10.0 assists in 1 game, Issac Lane 35.0 points in 1 game): a team with one game passes "60% of the team's games". Leaders now require the player's team to be in `teams` for the season. Threes made has a tie at 4.091 (Georgia State, NC State); ranking breaks it by athlete id, which is arbitrary.
4. **Ranking movers needed the season filter.** The first version also returned the April 2026 final poll of the previous season, because "latest poll" was taken across seasons. Now the latest season only.
5. **`tv` was an empty string for games with no TV listing**, which hid the streaming fallback in `where_to_watch`; fixed with `nullif`. All ten slate games now show where to watch (DePaul @ St. John's shows Peacock, a streaming listing).
6. **`mart_validated_games` contains scheduled games**, so quarantine rules written for final games do not touch the schedule; fine, but the upcoming mart relies on that.
7. Upsets count games only when the consensus underdog wins and the spread is at least 3; a pick'em or a one-point favourite is not an upset by this rule. The spread sign convention (negative = home favoured) was verified on 5,507 final games, not taken from documentation.
8. `include_non_d1: false` also removes non-D1 games from the as-of averages, not only from the output; flip the switch and the numbers of both change.

**Start 2026-12-14 9:56 AM / End 10:09 AM : 13:19**
