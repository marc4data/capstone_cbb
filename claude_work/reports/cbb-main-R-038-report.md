# cbb-main-R-038 report: freshness on every daily table; standouts, matchup score and leader ties

Requests R-038, R-035, R-039, R-040. Requirements DQ-07, AG-02, FR-36. CBBD API calls: 0. Run 2026-12-14 (US/Eastern), by hand against Snowflake, query tag `task=R-038`.

`cbb_daily` was **not paused**: the round finished about 2:02 PM Pacific, before the 3:45 PM limit. No `airflow dags test` was run; the DAG did not change.

## New and changed config (`include/cbb/config.yaml`, mirrored in `dbt/dbt_project.yml`)
```
standout: {min_points: 20, min_points_z: 2.5, min_minutes: 20, min_prior_games: 5, window_days: 7, max_player_games: 10}
max_poll_age_days: 9
z_min_prior_games: 5
```

## Freshness (R-038)
`rankings`, `teams`, `stats_player_season`, `ratings_adjusted` now warn after 30 h and error after 54 h. `conferences`, `conferences_history`, `plays_types` stay without, with a yml comment.
`dbt source freshness`: **PASS 10 of 10** (games, games_media, lines, games_teams, games_players, plays_date, rankings, teams, stats_player_season, ratings_adjusted).

## Poll staleness
New test `dbt/tests/dq_ap_poll_not_stale.sql`, severity warn. Today: **PASS**; latest AP poll 2026-12-07, 7 days old (limit 9). "In season" means today is between the first and last non-exhibition game of the latest season in `mart_validated_games`, the schedule window included.

## Standouts, before and after (R-035)
Player candidates 153 -> **10** (63 pass the rule; the cap keeps 10). Team upsets unchanged at 34. Lowest among the 10: 21 points, 7 earlier games, z 4.39.

| Old top 10 | Pts | Avg | z | Now |
|---|---|---|---|---|
| Bradley Floyd | 14 | 3.67 | 10.01 | left (under 20) |
| Makhai Valentine | 30 | 6.56 | 8.03 | **stayed** |
| Devin Dinkins | 13 | 1.00 | 7.94 | left (under 20) |
| Robert Jurkovic | 10 | 1.00 | 7.79 | left (under 20) |
| Theo Pierre-Justin | 19 | 1.67 | 7.70 | left (under 20) |
| De'Undrae Perteete Jr. | 16 | 2.43 | 7.49 | left (under 20) |
| Keyshawn Hall | 40 | 18.09 | 6.41 | **stayed** |
| Daye Kaba | 16 | 6.33 | 6.33 | left (under 20) |
| Harry Bates | 19 | 3.30 | 6.08 | left (under 20) |
| Terrick Smith | 12 | 2.00 | 5.77 | left (under 20) |

New top 10 (points / average before / z): Makhai Valentine 30/6.56/8.03; Keyshawn Hall 40/18.09/6.41; Maki Johnson 26/5.89/5.55; Jack Benter 28/6.18/5.33; Armoni Zeigler 28/10.00/4.77; Duor Duor 21/3.14/4.69; Dwayne Wimbley Jr. 27/11.25/4.62; Mason Klabo 30/10.44/4.54; Victor Vanderstraeten 23/9.00/4.47; Evan Ramsey 34/9.67/4.39.

## Matchup score (R-039)
289 of 300 upcoming games have no line. `has_line` added to `mart_upcoming_games` and `mart_weekend_slate`.

| New # | Date | Game | Line | Score (old) |
|---|---|---|---|---|
| 1 | 12-20 | Virginia @ UConn | no | 97.3 (68.1) |
| 2 | 12-20 | Illinois @ Missouri | no | 81.8 (57.3) |
| 3 | 12-19 | NC State @ Ole Miss | no | 80.8 (56.6) |
| 4 | 12-20 | Houston @ Florida State | no | 80.5 (56.4) |
| 5 | 12-18 | Missouri @ Indiana | no | 80.2 (56.2) |
| 6 | 12-19 | DePaul @ St. John's | no | 80.1 (56.1) |
| 7 | 12-19 | Gonzaga @ Michigan State | no | 80.1 (56.1) |
| 8 | 12-19 | BYU @ San Diego State | no | 79.8 (55.9) |
| 9 | 12-19 | Ohio State @ Kansas | no | 79.6 (55.7) |
| 10 | 12-19 | Arkansas @ Arizona | no | 79.3 (55.5) |

Arizona State @ Oregon State: #2 -> #15, score unchanged at 67.3.
**Weekend slate** (12-18 to 12-20), ranks 1 to 10: the same ten games in the same order as before, all without a line: Virginia @ UConn 97.3; Illinois @ Missouri 81.8; NC State @ Ole Miss 80.8; Houston @ Florida State 80.5; Missouri @ Indiana 80.2; DePaul @ St. John's 80.1; Gonzaga @ Michigan State 80.1; BYU @ San Diego State 79.8; Ohio State @ Kansas 79.6; Arkansas @ Arizona 79.3.

## Leader ties (R-040)
Threes made: Jaden Jackson (Georgia State) and Paul McNeil Jr. (NC State), both 4.091, are now both **rank 1**; Wes Enis is 3. The `category x athlete` grain test passes. The `category x leader_rank` uniqueness test was removed, since ties make it false by design.

## Guards watched failing (all restored; checksums matched)
| Break | Red |
|---|---|
| `rankings` freshness set to null | `test_every_raw_dataset_is_a_dbt_source_and_daily_ones_have_freshness` (renamed from `..._game_level_ones_...`) |
| Old matchup formula | unit test `matchup_score_does_not_punish_a_game_with_no_line` (45.0, expected 64.3) |
| `z_min_prior_games` back to 3 | unit test `points_z_uses_only_earlier_games_and_needs_five_of_them` and `test_dbt_project_agrees_with_config_yaml` |
| `max_poll_age_days` 30 in dbt only | `test_dbt_project_agrees_with_config_yaml` |
| `as_of_date` 2026-12-20 | `dq_ap_poll_not_stale` WARN 1 |

## Counts
- `dbt build --exclude-resource-type test`: PASS=40 ERROR=0.
- `dbt test --exclude-resource-type unit_test`: PASS=72 WARN=4 ERROR=0 (the same 4 known warnings).
- `pytest -q`: 111 passed, lineage guard included.

## Findings
1. **A game's score can now drop when its line arrives.** Without a line a game is scored as if its closeness matched its other parts. Virginia @ UConn is 97.3 today; with a 5-point spread it would be 88.1. So early in the week the top of the list is games with no line. If that is not wanted, an alternative is to give a missing line an average closeness. For Marc.
2. **The pick'em unit test cannot make "no line" equal to "pick'em".** Under the specified formula a pick'em still scores higher (75.0 against 64.3), because closeness 1 is a bonus. The test asserts both exact values.
3. `has_line` is defined by the spread (`consensus_spread is not null`), not by `n_books = 0`, because a book can post a total only. Today no upcoming game differs between the two.
4. "At most 10 per week" is applied to the rolling `window_days` (7) window, not to calendar weeks.
5. The standout rule itself (20 points, cap of 10) has no test of its own; it is shown by the counts above.
6. Expected from the rule, not observed: the poll warning will likely fire between the last weekly AP poll in March and the end of the tournament.
7. `CLAUDE.md` and `notebooks/explore_raw.ipynb` were already staged by someone else and are not part of this round's commit.

**Start 2026-12-14 1:55 PM / End 2:02 PM : 06:52**
