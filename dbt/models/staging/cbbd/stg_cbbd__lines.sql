{{ config(tags=['staging']) }}
{#- One row per game per sportsbook. -#}
with raw as ({{ latest_raw('lines', ['"game_id"']) }})
select
    raw."game_id"::bigint            as game_id,
    l.value:provider::string         as provider,
    raw."game_date"::date            as game_date,
    raw."season"::int                as season,
    l.value:spread::float            as spread,
    l.value:overUnder::float         as over_under,
    l.value:spreadOpen::float        as spread_open,
    l.value:overUnderOpen::float     as over_under_open,
    l.value:homeMoneyline::int       as home_moneyline,
    l.value:awayMoneyline::int       as away_moneyline,
    raw."_loaded_at_utc"             as loaded_at_utc
from raw, lateral flatten(input => parse_json(raw."record_json"):lines) l
