{{ config(tags=['staging']) }}
{#- Conference membership by season range, from the history endpoint: one row per conference per team stint. -#}
with raw as ({{ latest_raw('conferences_history', ['"conference_id"']) }})
select
    raw."conference_id"::bigint as conference_id,
    t.value:id::bigint          as team_id,
    t.value:school::string      as school,
    t.value:startSeason::int    as start_season,
    t.value:endSeason::int      as end_season,
    raw."_loaded_at_utc"        as loaded_at_utc
from raw, lateral flatten(input => parse_json(raw."record_json"):teams) t
