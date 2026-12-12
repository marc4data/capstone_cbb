# CBBD API scope (decided 2026-12-11)

All four tiers from the first-pass exploration are in scope: Core, Should, May and Out. Seasons 2025 and 2026
(CBBD's `season` is the year the season ends, so 2026 is 2025-26) are landed first, raw, as local files under
`explore/raw/`. Data models, dbt transformations and the historical and incremental load design come next,
using what that raw data shows.

| Tier | Endpoints | How they are pulled |
|---|---|---|
| Core | games, games/teams, games/players, plays/date, plays/types, rankings, scoreboard, teams, conferences, conferences/history | games, games/teams: 30-day windows; games/players: 16-day windows; all split in half automatically when a response reaches the API's cap. plays/date: one call per UTC date. |
| Should | stats/player/season, ratings/adjusted, games/media | season-wide, or windowed like games |
| May | venues, teams/roster, teams/directory, recruiting/portal, draft/picks, ratings/elo, ratings/srs, ratings/history, stats/team/season, stats/team/leaderboard, stats/team/shooting/season, stats/player/shooting/season | season-wide; shooting by conference; ratings/history by team |
| Out | lines, lines/providers, lineups/team, substitutions/team, recruiting/players, recruiting/teams, draft/teams, draft/positions, teams/{id}/season/{season}/overview | lines windowed; lineups, substitutions and overview per team |

**Left out on purpose** because each repeats data already pulled: plays/game, plays/team, plays/player,
plays/tournament (all subsets of plays/date), substitutions/game, substitutions/player, lineups/game
(subsets of the per-team pulls).

## Facts from the API's own documentation (spec 1.32.1) that shape every pull
- games, games/media, games/teams and lines return **up to 3,000 games** per call; games/players **up to 1,000**; results are ordered by start date and silently truncated. A call that returns the cap is incomplete: split the window.
- plays/date takes a **UTC** date. A game that starts late in the UTC day can run past midnight UTC.
- stats shooting endpoints need a team or a conference. ratings/history needs a date or a team.
- `GET /info` consumes no calls and reports the shared pool (limit 75,000 a month, football and basketball together).

## Note against REQUIREMENTS.md (spec not edited)
REQUIREMENTS.md section 2 puts betting models out of scope. Landing `lines` as raw data is not a betting model,
but the spec's scope list and this document now differ. Marc decides whether to amend the spec.
