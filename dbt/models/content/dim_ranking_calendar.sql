{#- FR-37: the explicit calendar of polls. One row per published poll per season: the poll date, the Monday of its week
    (`ranking_week_start`), and the previous poll the same provider published (so a holiday gap is visible, never assumed to be 7 days). -#}
with polls as (
    select distinct season, poll_type, week, poll_date_utc::date as poll_date
    from {{ ref('stg_cbbd__rankings') }}
    where rank is not null
)
select season, poll_type, week, poll_date,
       {{ week_start('poll_date') }} as ranking_week_start,
       lag(poll_date) over (partition by season, poll_type order by poll_date) as prev_poll_date,
       datediff(day, lag(poll_date) over (partition by season, poll_type order by poll_date), poll_date) as days_since_prev_poll
from polls
