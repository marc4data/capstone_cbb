{#- One row per game: scores, status, venue, UTC and local time, a consensus spread and total from stg_cbbd__lines. -#}
with lines as (
    select game_id, avg(spread) as consensus_spread, avg(over_under) as consensus_total, count(*) as n_books
    from {{ ref('stg_cbbd__lines') }}
    group by 1
),
teams as (select distinct team_id from {{ ref('stg_cbbd__teams') }})
select g.*,
       l.consensus_spread, l.consensus_total, coalesce(l.n_books, 0) as n_books,
       g.home_team_id in (select team_id from teams) as home_is_d1,
       g.away_team_id in (select team_id from teams) as away_is_d1
from {{ ref('stg_cbbd__games') }} g
left join lines l on l.game_id = g.game_id
