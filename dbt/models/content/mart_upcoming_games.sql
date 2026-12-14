{#- Next N days (content.upcoming.days) by game_date_local, today included. One row per game. Reads validated games only (FR-36).
    matchup_score: 100 * (w_strength * strength + w_closeness * closeness + w_ranked * ranked), weights in config. A game with no
    spread yet (has_line false) is scored on strength and ranked only, their weights rescaled to sum to 1 (R-039). -#}
{% set c = var('content') %}{% set m = c['matchup_score'] %}
with today as (select {{ as_of_date() }} as d),
season as (select max(season) as s from {{ ref('mart_validated_games') }} where status = 'final'),
games as (
    select g.* from {{ ref('mart_validated_games') }} g, today
    where g.status = 'scheduled' and g.game_kind <> 'exhibition'
      and g.game_date_local >= today.d and g.game_date_local < dateadd(day, {{ c['upcoming']['days'] }}, today.d)
),
ratings as (
    select r.team_id, r.season, r.net_rating, r.net_rank, percent_rank() over (partition by r.season order by r.net_rating) as net_pct
    from {{ ref('stg_cbbd__adjusted_ratings') }} r
),
latest_polls as (
    select r.team_id, r.poll_type, r.rank
    from {{ ref('stg_cbbd__rankings') }} r
    join (select season, poll_type, max(poll_date) as poll_date from {{ ref('dim_ranking_calendar') }} group by 1, 2) l
      on l.season = r.season and l.poll_type = r.poll_type and l.poll_date = r.poll_date_utc::date
    where r.rank is not null and r.season = (select s from season)
),
tv as (
    select game_id,
           nullif(listagg(distinct case when broadcast_type = 'TV' then broadcast_name end, ', ') within group (order by case when broadcast_type = 'TV' then broadcast_name end), '') as tv,
           nullif(listagg(distinct case when broadcast_type = 'Streaming' then broadcast_name end, ', ') within group (order by case when broadcast_type = 'Streaming' then broadcast_name end), '') as streaming
    from {{ ref('stg_cbbd__broadcasts') }} group by 1
),
scored as (
    select g.game_id, g.season, g.game_date_local, g.tipoff_local, g.tipoff_utc, g.start_time_tbd, g.game_kind, g.neutral_site, g.conference_game,
           g.home_team_id, g.home_team, g.away_team_id, g.away_team,
           hp.rank as home_ap_rank, ap.rank as away_ap_rank, hc.rank as home_coaches_rank, ac.rank as away_coaches_rank,
           hr.net_rating as home_net_rating, ar.net_rating as away_net_rating, hr.net_rank as home_net_rank, ar.net_rank as away_net_rank,
           g.consensus_spread, g.consensus_total, g.n_books, g.consensus_spread is not null as has_line, tv.tv, tv.streaming, g.home_is_d1 and g.away_is_d1 as both_d1,
           (coalesce(hr.net_pct, 0) + coalesce(ar.net_pct, 0)) / 2 as strength,
           case when g.consensus_spread is null then 0 else 1 - least(abs(g.consensus_spread), {{ m['spread_cap'] }}) / {{ m['spread_cap'] }} end as closeness,
           ((coalesce(hp.rank, hc.rank) is not null)::int + (coalesce(ap.rank, ac.rank) is not null)::int) / 2.0 as ranked
    from games g
    left join ratings hr on hr.team_id = g.home_team_id and hr.season = g.season
    left join ratings ar on ar.team_id = g.away_team_id and ar.season = g.season
    left join latest_polls hp on hp.team_id = g.home_team_id and hp.poll_type = 'AP Top 25'
    left join latest_polls ap on ap.team_id = g.away_team_id and ap.poll_type = 'AP Top 25'
    left join latest_polls hc on hc.team_id = g.home_team_id and hc.poll_type = 'Coaches Poll'
    left join latest_polls ac on ac.team_id = g.away_team_id and ac.poll_type = 'Coaches Poll'
    left join tv on tv.game_id = g.game_id
)
select *, round(100 * case when has_line
           then {{ m['w_strength'] }} * strength + {{ m['w_closeness'] }} * closeness + {{ m['w_ranked'] }} * ranked
           else ({{ m['w_strength'] }} * strength + {{ m['w_ranked'] }} * ranked) / ({{ m['w_strength'] }} + {{ m['w_ranked'] }})
       end, 1) as matchup_score
from scored
