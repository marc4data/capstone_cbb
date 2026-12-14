{{ config(tags=['staging']) }}
with raw as ({{ latest_raw('plays_date', ['"play_id"']) }}),
j as (select parse_json("record_json") as r, * from raw)
select
    "play_id"::bigint                       as play_id,
    "game_id"::bigint                       as game_id,
    "game_date"::date                       as game_date,
    "season"::int                           as season,
    r:seasonType::string                    as season_type,
    r:playType::string                      as play_type,
    r:teamId::bigint                        as team_id,
    r:isHomeTeam::boolean                   as is_home_team,
    r:period::int                           as period,
    case when r:period::int <= 2 then r:period::string
         when r:period::int = 3 then 'OT'
         when r:period::int = 4 then '2OT'
         when r:period::int >= 5 then '3OT+' end as period_label,
    r:clock::string                         as clock,
    r:secondsRemaining::int                 as seconds_remaining,
    r:homeScore::int                        as home_score,
    r:awayScore::int                        as away_score,
    r:homeWinProbability::float             as home_win_probability,
    r:scoringPlay::boolean                  as scoring_play,
    r:shootingPlay::boolean                 as shooting_play,
    r:scoreValue::int                       as score_value,
    {{ utc_ts('r:wallclock::string') }}     as wallclock_utc,
    r:playText::string                      as play_text,
    r:participants                          as participants,
    r:shotInfo                              as shot_info,
    "_loaded_at_utc"                        as loaded_at_utc
from j
