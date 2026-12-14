{#- R-044: the coming Friday to Sunday in game_tz (the rest of this weekend if today is Saturday or Sunday), a day-based view:
    the best games_per_day games of each game day by matchup_score. day_rank is 1 to N within a day, slate_rank across the slate. -#}
{% set n = var('content')['slate']['games_per_day'] %}
with today as (select {{ as_of_date() }} as d),
wk as (
    select greatest(d, dateadd(day, 5 - dayofweekiso(d), d)) as first_day,
           dateadd(day, 5 - dayofweekiso(d) + 2, d) as last_day
    from today
),
games as (
    select u.*, w.first_day as slate_from, w.last_day as slate_to,
           row_number() over (partition by u.game_date_local order by u.matchup_score desc, u.game_id) as day_rank
    from {{ ref('mart_upcoming_games') }} u, wk w
    where u.game_date_local between w.first_day and w.last_day and u.both_d1
    qualify day_rank <= {{ n }}
)
select row_number() over (order by matchup_score desc, game_id) as slate_rank, day_rank, slate_from, slate_to,
       game_id, game_date_local, tipoff_local, start_time_tbd, home_team, away_team, home_ap_rank, away_ap_rank,
       home_coaches_rank, away_coaches_rank, consensus_spread, consensus_total, n_books, has_line, neutral_site, matchup_score,
       tv, streaming, coalesce(tv, streaming) as where_to_watch
from games
