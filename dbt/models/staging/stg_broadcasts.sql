{{ config(tags=['staging']) }}
{#- One row per game per broadcast (TV, streaming); also the current tip-off the media feed reports. -#}
with raw as ({{ latest_raw('games_media', ['"game_id"']) }})
select
    raw."game_id"::bigint                         as game_id,
    b.value:broadcastType::string                 as broadcast_type,
    b.value:broadcastName::string                 as broadcast_name,
    raw."game_date"::date                         as game_date,
    {{ utc_ts('parse_json(raw."record_json"):startDate::string') }} as tipoff_utc,
    raw."_loaded_at_utc"                          as loaded_at_utc
from raw, lateral flatten(input => parse_json(raw."record_json"):broadcasts) b
