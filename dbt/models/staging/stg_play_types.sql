{{ config(tags=['staging']) }}
with raw as ({{ latest_raw('plays_types', ['"play_type_id"']) }}),
j as (select parse_json("record_json") as r, * from raw)
select "play_type_id"::bigint as play_type_id, r:name::string as name, "_loaded_at_utc" as loaded_at_utc from j
