{#- FR-37. The latest poll of each provider against the poll that provider published before it, with the poll date, the
    ranking_week_start and the days between the two (a holiday gap shows as 14). Teams entering and leaving the poll included. -#}
select m.*, m.places_gained is not null and m.places_gained <> 0 as is_mover
from {{ ref('int_ranking_moves') }} m
where (m.season, m.poll_type, m.poll_date) in (
    select season, poll_type, max(poll_date) from {{ ref('dim_ranking_calendar') }}
    where season = (select max(season) from {{ ref('dim_ranking_calendar') }}) group by 1, 2
)
  and m.poll_type in ({{ "'" ~ var('content')['polls'] | join("','") ~ "'" }})
