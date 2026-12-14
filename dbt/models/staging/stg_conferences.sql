{{ config(tags=['staging']) }}
with raw as ({{ latest_raw('conferences', ['"conference_id"']) }}),
j as (select parse_json("record_json") as r, * from raw)
select "conference_id"::bigint as conference_id, r:name::string as name, r:abbreviation::string as abbreviation,
       r:shortName::string as short_name, "_loaded_at_utc" as loaded_at_utc
from j
