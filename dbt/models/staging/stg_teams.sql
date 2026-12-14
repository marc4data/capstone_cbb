{{ config(tags=['staging']) }}
with raw as ({{ latest_raw('teams', ['"season"', '"team_id"']) }}),
j as (select parse_json("record_json") as r, * from raw)
select
    "team_id"::bigint as team_id, "season"::int as season,
    r:school::string as school, r:mascot::string as mascot, r:abbreviation::string as abbreviation,
    r:displayName::string as display_name, r:conferenceId::bigint as conference_id, r:conference::string as conference,
    r:currentVenueId::bigint as venue_id, r:currentVenue::string as venue, r:currentCity::string as city, r:currentState::string as state,
    "_loaded_at_utc" as loaded_at_utc
from j
