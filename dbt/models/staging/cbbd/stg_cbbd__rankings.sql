{{ config(tags=['staging']) }}
with raw as ({{ latest_raw('rankings', ['"season"', '"week"', '"poll_type"', '"team_id"']) }}),
j as (select parse_json("record_json") as r, * from raw)
select
    "season"::int as season, "week"::int as week, "poll_type"::string as poll_type, "team_id"::bigint as team_id,
    r:seasonType::string as season_type,
    {{ utc_ts('r:pollDate::string') }} as poll_date_utc,
    r:ranking::int as rank, r:points::int as points, r:firstPlaceVotes::int as first_place_votes,
    r:team::string as team, r:conference::string as conference, "_loaded_at_utc" as loaded_at_utc
from j
