-- explore_raw.sql: a look at the base-level data in the raw Iceberg tables.
-- Run in a Snowsight worksheet, one statement at a time (Cmd+Enter on the cursor line), top to bottom.
-- Every raw table has: typed columns (season, game_date or week, the natural key), the FR-02 envelope
-- (_loaded_at_utc, _run_id, _source_endpoint, _request_params) and "record_json": the API record exactly as returned,
-- as a string. parse_json("record_json") turns it into a VARIANT you can walk with r:field::type.
-- Column and table names are lower case, so they are double-quoted.

use database DAY1_GLUE;
use schema "malex_cbb";

-- The date used by the per-game queries below. Change it to any date from 2025-11-03 to 2026-12-12.
set game_day = '2026-12-12';

-- 1. Row counts, every raw table.
select 'raw_games' as tbl, count(*) as row_count from "raw_games"
union all select 'raw_games_media', count(*) from "raw_games_media"
union all select 'raw_games_teams', count(*) from "raw_games_teams"
union all select 'raw_games_players', count(*) from "raw_games_players"
union all select 'raw_plays_date', count(*) from "raw_plays_date"
union all select 'raw_rankings', count(*) from "raw_rankings"
union all select 'raw_teams', count(*) from "raw_teams"
union all select 'raw_stats_player_season', count(*) from "raw_stats_player_season"
union all select 'raw_ratings_adjusted', count(*) from "raw_ratings_adjusted"
union all select 'raw_conferences', count(*) from "raw_conferences"
union all select 'raw_conferences_history', count(*) from "raw_conferences_history"
union all select 'raw_plays_types', count(*) from "raw_plays_types"
order by tbl;

-- 2. One raw row exactly as stored: typed columns, envelope and the record string.
select * from "raw_games" where "game_date" = $game_day::date limit 5;

-- 3. Games by season and status (final, scheduled, postponed, cancelled).
select "season", "status", count(*) as games, min("game_date") as first_day, max("game_date") as last_day
from "raw_games" group by 1, 2 order by 1, 2;

-- 4. The games on one day, with the record parsed. game_date is the UTC date of the tip-off.
select "game_id", "status",
       r:startDate::timestamp_ntz as tipoff_utc,
       r:awayTeam::string as away, r:awayPoints::int as away_pts,
       r:homeTeam::string as home, r:homePoints::int as home_pts,
       r:neutralSite::boolean as neutral, r:conferenceGame::boolean as conf_game,
       r:venue::string as venue, r:city::string as city, r:attendance::int as attendance,
       r:homePeriodPoints as home_by_half, r:awayPeriodPoints as away_by_half
from (select *, parse_json("record_json") as r from "raw_games")
where "game_date" = $game_day::date
order by tipoff_utc;

-- 5. Where to watch: broadcasts for that day's games (one row per broadcast).
select g."game_id", r:awayTeam::string as away, r:homeTeam::string as home,
       b.value:broadcastType::string as type, b.value:broadcastName::string as network
from (select *, parse_json("record_json") as r from "raw_games_media") g,
     lateral flatten(input => r:broadcasts) b
where g."game_date" = $game_day::date
order by 1;

-- 6. Team box scores for that day: one row per team per game. teamStats is nested.
select "game_id", r:team::string as team, r:opponent::string as opponent, r:isHome::boolean as is_home,
       r:teamStats:points:total::int as pts,
       r:teamStats:possessions::int as poss,
       r:teamStats:fieldGoals:made::int as fgm, r:teamStats:fieldGoals:attempted::int as fga,
       r:teamStats:threePointFieldGoals:made::int as fg3m, r:teamStats:threePointFieldGoals:attempted::int as fg3a,
       r:teamStats:rebounds:total::int as reb, r:teamStats:assists::int as ast,
       r:teamStats:turnovers:total::int as tov, r:teamStats:points:largestLead::int as largest_lead,
       r:pace::float as pace
from (select *, parse_json("record_json") as r from "raw_games_teams")
where "game_date" = $game_day::date
order by "game_id", is_home;

-- 7. Player box scores for that day: "players" is a list inside each team row, so flatten it.
select g."game_id", r:team::string as team, p.value:name::string as player, p.value:position::string as pos,
       p.value:starter::boolean as starter, p.value:minutes::int as min, p.value:points::int as pts,
       p.value:rebounds:total::int as reb, p.value:assists::int as ast,
       p.value:fieldGoals:made::int as fgm, p.value:fieldGoals:attempted::int as fga,
       p.value:threePointFieldGoals:made::int as fg3m, p.value:gameScore::float as game_score
from (select *, parse_json("record_json") as r from "raw_games_players") g,
     lateral flatten(input => r:players) p
where g."game_date" = $game_day::date
order by pts desc
limit 50;

-- 8. Play-by-play for the busiest game of that day, in order.
set gid = (select "game_id" from "raw_plays_date" where "game_date" = $game_day::date
           group by 1 order by count(*) desc limit 1);
select "play_id", r:period::int as period, r:clock::string as clock, r:team::string as team,
       r:playType::string as play_type, r:playText::string as play_text,
       r:awayScore::int as away, r:homeScore::int as home, r:scoringPlay::boolean as scoring,
       r:shotInfo as shot_info
from (select *, parse_json("record_json") as r from "raw_plays_date")
where "game_id" = $gid
order by period, r:secondsRemaining::int desc, "play_id";

-- 9. Plays per game: how big a game is, by season.
select "season", count(distinct "game_id") as games, count(*) as plays,
       round(count(*) / count(distinct "game_id")) as plays_per_game
from "raw_plays_date" group by 1 order by 1;

-- 10. Most common play types.
select parse_json("record_json"):playType::string as play_type, count(*) as plays
from "raw_plays_date" group by 1 order by 2 desc limit 25;

-- 11. Latest AP poll.
select "week", r:pollDate::date as poll_date, r:ranking::int as rank, r:team::string as team,
       r:conference::string as conf, r:points::int as points, r:firstPlaceVotes::int as first_place
from (select *, parse_json("record_json") as r from "raw_rankings")
where "season" = 2027 and "poll_type" ilike 'AP%'
  and "week" = (select max("week") from "raw_rankings" where "season" = 2027 and "poll_type" ilike 'AP%')
order by rank;

-- 12. Season scoring leaders so far (at least 5 games).
select r:name::string as player, r:team::string as team, r:position::string as pos, r:games::int as g,
       round(r:points::float / nullif(r:games::int, 0), 1) as ppg,
       round(r:rebounds:total::float / nullif(r:games::int, 0), 1) as rpg,
       r:trueShootingPct::float as ts_pct, r:usage::float as usage
from (select *, parse_json("record_json") as r from "raw_stats_player_season")
where "season" = 2027 and r:games::int >= 5
order by ppg desc
limit 25;

-- 13. Adjusted team ratings, best net rating first.
select r:team::string as team, r:conference::string as conf,
       r:offensiveRating::float as ortg, r:defensiveRating::float as drtg, r:netRating::float as net,
       r:rankings:net::int as net_rank
from (select *, parse_json("record_json") as r from "raw_ratings_adjusted")
where "season" = 2027
order by net desc
limit 25;

-- 14. Lineage: which load wrote each table, and when.
select 'raw_games' as tbl, "_run_id", "_source_endpoint", min("_loaded_at_utc") as first_loaded, max("_loaded_at_utc") as last_loaded, count(*) as row_count
from "raw_games" group by 1, 2, 3
union all
select 'raw_plays_date', "_run_id", "_source_endpoint", min("_loaded_at_utc"), max("_loaded_at_utc"), count(*)
from "raw_plays_date" group by 1, 2, 3
order by 1, 4;
