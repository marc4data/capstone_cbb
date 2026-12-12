# First-pass API exploration: every CBBD endpoint, once

Measured on 2026-12-11/12 with `scripts/explore_endpoints.py` through `CbbdClient` (logged, budget-guarded, caller `adhoc`).
Real samples are in `explore/samples/` (git-ignored; first 100 rows of each response). The raw spec is `explore/openapi.json`
(42 GET paths, API version 1.32.1, taken from the public Swagger page, not a data call).

## Calls used
- 61 calls from this checkout, all `adhoc`, logged in `logs/api_calls.jsonl`.
- The API's own counter (`GET /info`) moved from 932 to 973 used: the counter is shared with the football project and is the authority; our log only sees our own calls.
- **`/info` says the monthly limit is 75,000, not 70,000** as in REQUIREMENTS.md, resets 2027-01-01 (UTC), and `sharedPool: true`.

## Endpoint results
| Sample | Endpoint | Params used | Rows | MB | Proposed scope |
|---|---|---|---|---|---|
| venues | `venues` |  | 992 | 0.13 | maybe dim |
| conferences | `conferences` |  | 34 | 0.00 | CORE dim |
| conferences_history | `conferences/history` |  | 34 | 0.15 | CORE (conference changes, FR-33) |
| lines_providers | `lines/providers` |  | 6 | 0.00 | OUT |
| plays_types | `plays/types` |  | 35 | 0.00 | CORE lookup for plays |
| draft_teams | `draft/teams` |  | 39 | 0.01 | OUT |
| draft_positions | `draft/positions` |  | 7 | 0.00 | OUT |
| draft_picks | `draft/picks` | year=2025 | 59 | 0.02 | MAY |
| teams_directory | `teams/directory` | season=2026 | 1 | 0.07 | maybe: list of seasons per team |
| teams | `teams` | season=2026 | 365 | 0.51 | CORE dim_team |
| teams_roster | `teams/roster` | season=2026, team=Duke | 1 | 0.00 | MAY (names, positions) |
| team_season_overview | `teams/72/season/2026/overview` |  | 1 | 0.03 | maybe |
| games | `games` | season=2026, startDateRange=2026-03-12T00:00:00Z, endDateRange=2026-03-14T00:00:00Z | 80 | 0.07 | CORE (FR-01) |
| games_media | `games/media` | season=2026, startDateRange=2026-03-12T00:00:00Z, endDateRange=2026-03-14T00:00:00Z | 80 | 0.04 | SHOULD: TV network for 'where to watch' posts |
| games_teams | `games/teams` | season=2026, startDateRange=2026-03-12T00:00:00Z, endDateRange=2026-03-14T00:00:00Z | 160 | 0.33 | CORE (team box scores) |
| games_players | `games/players` | season=2026, startDateRange=2026-03-12T00:00:00Z, endDateRange=2026-03-14T00:00:00Z | 160 | 1.20 | CORE (player box scores; players nested) |
| scoreboard | `scoreboard` |  | 170 | 0.12 | CORE live (FR-11) |
| plays_game | `plays/game/372303` |  | 630 | 0.96 | alt to plays/date, not needed |
| substitutions_game | `substitutions/game/372303` |  | 128 | 0.06 | OUT (heavy) |
| lineups_game | `lineups/game/372303` |  | 63 | 0.11 | OUT |
| plays_date | `plays/date` | date=2026-03-13 | 17,335 | 25.95 | CORE (FR-40 scale) |
| plays_team | `plays/team` | season=2026, team=Duke | 16,858 | 24.15 | not needed |
| substitutions_team | `substitutions/team` | season=2026, team=Duke | 1,294 | 0.55 | OUT |
| lineups_team | `lineups/team` | season=2026, team=Duke | 98 | 0.18 | OUT |
| stats_team_season | `stats/team/season` | season=2026 | 727 | 1.20 | SHOULD |
| stats_team_leaderboard | `stats/team/leaderboard` | season=2026 | 365 | 0.91 | maybe |
| stats_team_shooting | `stats/team/shooting/season` | team=Duke | 1 | - | MAY |
| stats_player_season | `stats/player/season` | season=2026 | 10,023 | 9.43 | SHOULD: season averages for z-score (AG-02) and leaders |
| stats_player_shooting | `stats/player/shooting/season` | team=Duke | 11 | - | MAY |
| ratings_srs | `ratings/srs` | season=2026 | 365 | 0.03 | MAY |
| ratings_adjusted | `ratings/adjusted` | season=2026 | 365 | 0.08 | SHOULD: cheap team strength for standout/upcoming games |
| ratings_elo | `ratings/elo` | season=2026 | 365 | 0.04 | MAY |
| ratings_history | `ratings/history` | season=2026, team=Duke | 160 | 0.05 | MAY |
| rankings | `rankings` | season=2026 | 1,633 | 0.38 | CORE (FR-37) |
| lines | `lines` | season=2026, startDateRange=2026-03-12T00:00:00Z, endDateRange=2026-03-14T00:00:00Z | 80 | 0.05 | OUT (betting is out of scope) |
| recruiting_players | `recruiting/players` | year=2026 | 400 | 0.18 | OUT unless wanted |
| recruiting_teams | `recruiting/teams` | year=2026 | 147 | 0.02 | OUT |
| recruiting_portal | `recruiting/portal` | year=2026 | 1,587 | 0.52 | MAY (transfer news, FR-31 transfers) |
| plays_player | `` | playerId from games/players | 992 | - |  |
| substitutions_player | `` | playerId from games/players | 115 | - | OUT |
| plays_tournament | `` | tournament=NCAA | 29,965 | - | not needed |

Rows are what one call returned (not the whole season unless the params say so). 400s on the two shooting endpoints first
came back as "Either team or conference parameter is required"; the rows shown are from `team=Duke`.

## What the data tells us
1. **plays/date is the right way to fetch plays.** One call returned 17,335 plays (26 MB) for 2026-03-13, a busy day. One game is about 630 plays.
   Per game would be about 5,000+ calls a season; per date is about 150. FR-40 (over 1M plays) is likely met by a season or two. These are estimates; FR-07 must measure a whole season.
2. **Play-by-play depth varies by era.** `plays/date` returned 0 rows for 2003-03-14, 2,403 for 2010, 12,473 for 2015, 17,335 for 2026. `onFloor` was empty in 2010 and 2015 samples. 2020-03-14 is 0 (tournaments cancelled).
3. **Game scores go back at least to 1985** (46 final games with scores on 1985-03-14). Player box scores exist for 2003 (82 team rows) but the nested `players` list was empty for the first row; needs a check.
4. **Rankings** go back to at least 1985 (39 rows, week 1) and 2003 (161 rows).
5. **`games/teams` and `games/players` nest their detail** (`teamStats`/`opponentStats` dicts, `players` list). FR-02 allows a JSON string column for nested objects; flattening happens in dbt staging.
6. **The scoreboard returned 170 games with `period` and `clock` null**: nothing was live at the time. The live schema for in-progress games is still unobserved. Do this probe during a game.
7. **Nulls**: `tournament`, seeds, `homeWinProbability` and `excitement` were null across the sampled window (March 12 to 14); non-null for NCAA/NIT games on March 20 to 22. Do not conclude the fields are unused.
8. **`stats/*/shooting/season` need `team` or `conference`** (about 34 conference calls a season), the other season stats endpoints do not.
9. **Name keys exist alongside ids** (`team`, `conference` as strings, and `teamId`): rule 7 applies, join on ids.

## Proposed scope for the first build (needs Marc's decision)
- **CORE**: games, games/teams, games/players, plays/date, plays/types, rankings, scoreboard (live), teams, conferences, conferences/history.
- **SHOULD**: stats/player/season (season averages for the z-score rule AG-02), ratings/adjusted, games/media (TV network for 'where to watch' posts).
- **MAY**: venues, teams/roster, recruiting/portal (transfers), draft/picks, ratings/elo and srs.
- **OUT**: lines (betting is out of scope), lineups, substitutions, recruiting players and teams, draft teams and positions.

## History depth for D3 (decades back)
Games and rankings reach back to the 1980s, box scores to at least 2003, plays to about 2010 with growing detail. The reachable plan:
games, rankings and team stats as far back as wanted (cheap, about one call per season each), box scores from 2003, plays from 2010 or 2015.
Each earlier era is a few calls to probe; the whole backfill still needs the FR-07 season measurement.

## Not verified
- Whole-season sizes (all samples above are windows or single dates); FR-07 measures them.
- Behaviour on a live game day; 429 handling against the real API (only unit-tested).
- Whether `plays/date` pages or truncates on the heaviest days (March Madness).
