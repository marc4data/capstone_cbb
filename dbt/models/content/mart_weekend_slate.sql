{#- The coming Friday to Sunday in game_tz (the rest of this weekend if today is Saturday or Sunday), best N by matchup_score. -#}
{% set n = var('content')['weekend_slate']['top_n'] %}
with today as (select {{ as_of_date() }} as d),
wk as (
    select greatest(d, dateadd(day, 5 - dayofweekiso(d), d)) as first_day,
           dateadd(day, 5 - dayofweekiso(d) + 2, d) as last_day
    from today
)
select row_number() over (order by u.matchup_score desc, u.game_id) as slate_rank, w.first_day as slate_from, w.last_day as slate_to,
       u.game_id, u.game_date_local, u.tipoff_local, u.home_team, u.away_team, u.home_ap_rank, u.away_ap_rank,
       u.home_coaches_rank, u.away_coaches_rank, u.consensus_spread, u.consensus_total, u.n_books, u.has_line, u.neutral_site, u.matchup_score,
       u.tv, u.streaming, coalesce(u.tv, u.streaming) as where_to_watch
from {{ ref('mart_upcoming_games') }} u, wk w
where u.game_date_local between w.first_day and w.last_day and u.both_d1
qualify slate_rank <= {{ n }}
