{{ config(tags=['staging']) }}
{#- FR-30/31/32: one row per game_id (latest load), CBBD ids as keys, UTC tip-off plus the game-local time. -#}
with raw as ({{ latest_raw('games', ['"game_id"']) }}),
j as (select parse_json("record_json") as r, * from raw)
select
    "game_id"::bigint                                        as game_id,
    "season"::int                                            as season,
    r:seasonType::string                                     as season_type,
    r:gameType::string                                       as game_type_code,
    r:tournament::string                                     as tournament,
    case
        when r:seasonType::string = 'preseason' or r:gameType::string in ({{ "'" ~ var('exhibition_game_types') | join("','") ~ "'" }}) then 'exhibition'
        when r:seasonType::string = 'postseason' then 'postseason'
        when r:gameType::string = 'TRNMNT' then 'tournament'
        when r:gameType::string = 'STD' then 'regular'
    end                                                      as game_kind,
    lower("status")::string                                  as status,
    r:startTimeTbd::boolean                                  as start_time_tbd,
    {{ utc_ts('r:startDate::string') }}                      as tipoff_utc,
    '{{ game_tz() }}'                                        as local_tz,
    {{ to_game_local(utc_ts('r:startDate::string')) }}       as tipoff_local,
    {{ to_game_local(utc_ts('r:startDate::string')) }}::date as game_date_local,
    "game_date"::date                                        as game_date,
    r:neutralSite::boolean                                   as neutral_site,
    r:conferenceGame::boolean                                as conference_game,
    r:gameNotes::string                                      as game_notes,
    r:attendance::int                                        as attendance,
    r:excitement::float                                      as excitement,
    r:venueId::bigint                                        as venue_id,
    r:venue::string                                          as venue,
    r:city::string                                           as city,
    r:state::string                                          as state,
    r:homeTeamId::bigint                                     as home_team_id,
    r:homeTeam::string                                       as home_team,
    r:homeConferenceId::bigint                               as home_conference_id,
    r:homePoints::int                                        as home_points,
    r:homeSeed::int                                          as home_seed,
    r:homeWinner::boolean                                    as home_winner,
    r:homePeriodPoints                                       as home_period_points,
    r:homeTeamEloStart::int                                  as home_elo_start,
    r:homeTeamEloEnd::int                                    as home_elo_end,
    r:awayTeamId::bigint                                     as away_team_id,
    r:awayTeam::string                                       as away_team,
    r:awayConferenceId::bigint                               as away_conference_id,
    r:awayPoints::int                                        as away_points,
    r:awaySeed::int                                          as away_seed,
    r:awayWinner::boolean                                    as away_winner,
    r:awayPeriodPoints                                       as away_period_points,
    r:awayTeamEloStart::int                                  as away_elo_start,
    r:awayTeamEloEnd::int                                    as away_elo_end,
    "_loaded_at_utc"                                         as loaded_at_utc
from j
