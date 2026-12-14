{{ config(severity='warn', tags=['DQ-07']) }}
{#- R-038: raw_rankings is reloaded every day, so its _loaded_at_utc stays fresh even when no new poll has published. In season
    (today between the first and last non-exhibition game of the latest season, the schedule window included) the latest AP
    poll must be no older than content.max_poll_age_days. A warning: polls skip weeks around the holidays. -#}
with today as (select {{ as_of_date() }} as d),
season as (
    select season, min(game_date_local) as first_day, max(game_date_local) as last_day
    from {{ ref('mart_validated_games') }}
    where game_kind <> 'exhibition' and season = (select max(season) from {{ ref('mart_validated_games') }})
    group by season
),
latest as (
    select max(c.poll_date) as poll_date
    from {{ ref('dim_ranking_calendar') }} c join season s on s.season = c.season
    where c.poll_type = 'AP Top 25'
)
select l.poll_date, datediff(day, l.poll_date, t.d) as age_days
from today t join season s on t.d between s.first_day and s.last_day cross join latest l
where l.poll_date is null or datediff(day, l.poll_date, t.d) > {{ var('content')['max_poll_age_days'] }}
