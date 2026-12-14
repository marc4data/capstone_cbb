{{ config(tags=['staging']) }}
with raw as ({{ latest_raw('ratings_adjusted', ['"season"', '"team_id"']) }}),
j as (select parse_json("record_json") as r, * from raw)
select
    "season"::int as season, "team_id"::bigint as team_id, r:team::string as team, r:conference::string as conference,
    r:offensiveRating::float as offensive_rating, r:defensiveRating::float as defensive_rating, r:netRating::float as net_rating,
    r:rankings.offense::int as offense_rank, r:rankings.defense::int as defense_rank, r:rankings.net::int as net_rank,
    "_loaded_at_utc" as loaded_at_utc
from j
