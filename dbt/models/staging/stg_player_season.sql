{{ config(tags=['staging']) }}
with raw as ({{ latest_raw('stats_player_season', ['"season"', '"team_id"', '"athlete_id"']) }}),
j as (select parse_json("record_json") as r, * from raw)
select
    "season"::int as season, "team_id"::bigint as team_id, "athlete_id"::bigint as athlete_id,
    r:name::string as player_name, r:position::string as position, r:team::string as team, r:conference::string as conference,
    r:games::int as games, r:starts::int as starts, r:minutes::int as minutes, r:points::int as points,
    r:assists::int as assists, r:steals::int as steals, r:blocks::int as blocks, r:turnovers::int as turnovers, r:fouls::int as fouls,
    r:rebounds.total::int as rebounds,
    r:fieldGoals.made::int as fgm, r:fieldGoals.attempted::int as fga,
    r:threePointFieldGoals.made::int as fg3m, r:threePointFieldGoals.attempted::int as fg3a,
    r:freeThrows.made::int as ftm, r:freeThrows.attempted::int as fta,
    r:usage::float as usage, r:offensiveRating::float as offensive_rating, r:defensiveRating::float as defensive_rating,
    r:netRating::float as net_rating, r:effectiveFieldGoalPct::float as effective_fg_pct, r:trueShootingPct::float as true_shooting_pct,
    "_loaded_at_utc" as loaded_at_utc
from j
