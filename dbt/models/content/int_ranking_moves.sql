{{ config(materialized='view', schema='staging') }}
{#- Every poll against the poll the same provider published before it (dim_ranking_calendar). A team in one and not the other
    entered or dropped out. -#}
with cal as (select * from {{ ref('dim_ranking_calendar') }} where prev_poll_date is not null),
ranked as (
    select season, poll_type, poll_date_utc::date as poll_date, team_id, team, rank, points
    from {{ ref('stg_cbbd__rankings') }} where rank is not null
),
cur as (
    select c.season, c.poll_type, c.poll_date, r.team_id, r.team, r.rank, r.points
    from cal c join ranked r on r.season = c.season and r.poll_type = c.poll_type and r.poll_date = c.poll_date
),
prev as (
    select c.season, c.poll_type, c.poll_date, r.team_id, r.team, r.rank
    from cal c join ranked r on r.season = c.season and r.poll_type = c.poll_type and r.poll_date = c.prev_poll_date
),
joined as (
    select coalesce(cur.season, prev.season) as season, coalesce(cur.poll_type, prev.poll_type) as poll_type,
           coalesce(cur.poll_date, prev.poll_date) as poll_date,
           coalesce(cur.team_id, prev.team_id) as team_id, coalesce(cur.team, prev.team) as team,
           cur.rank as rank, prev.rank as prev_rank, cur.points as points
    from cur full outer join prev
      on prev.season = cur.season and prev.poll_type = cur.poll_type and prev.poll_date = cur.poll_date and prev.team_id = cur.team_id
)
select j.season, j.poll_type, j.poll_date, cal.ranking_week_start, cal.prev_poll_date, cal.days_since_prev_poll,
       j.team_id, j.team, j.rank, j.prev_rank, j.points, j.prev_rank - j.rank as places_gained,
       case when j.prev_rank is null then 'entered'
            when j.rank is null then 'dropped_out'
            when j.rank < j.prev_rank then 'moved_up'
            when j.rank > j.prev_rank then 'moved_down'
            else 'unchanged' end as move
from joined j
join cal on cal.season = j.season and cal.poll_type = j.poll_type and cal.poll_date = j.poll_date
