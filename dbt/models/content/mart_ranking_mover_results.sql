{#- R-044: what happened between the two polls to each big mover (at least big_move_min_places, or entered or dropped out):
    every final game it played from the previous poll's date up to, not including, this poll's date. opponent_rank is the
    opponent's place in the previous poll, the one in force when the game was played. One row per poll_type, team and game; a
    mover with no game in the window has no row. -#}
{% set min_places = var('content')['movers']['big_move_min_places'] %}
with movers as (
    select * from {{ ref('mart_ranking_movers') }}
    where move in ('entered', 'dropped_out') or abs(places_gained) >= {{ min_places }}
),
polls as (select distinct m.season, m.poll_type, m.poll_date, c.prev_poll_date
          from movers m
          join {{ ref('dim_ranking_calendar') }} c on c.season = m.season and c.poll_type = m.poll_type and c.poll_date = m.poll_date),
prev_ranks as (
    select season, poll_type, poll_date_utc::date as poll_date, team_id, rank
    from {{ ref('stg_cbbd__rankings') }} where rank is not null
),
sides as (
    select game_id, season, game_date_local, neutral_site, home_team_id as team_id, away_team_id as opponent_id,
           home_team as team, away_team as opponent, home_team, away_team, home_points as team_score, away_points as opponent_score,
           'home' as side
    from {{ ref('mart_validated_games') }} where status = 'final' and game_kind <> 'exhibition'
    union all
    select game_id, season, game_date_local, neutral_site, away_team_id, home_team_id, away_team, home_team, home_team, away_team,
           away_points, home_points, 'away'
    from {{ ref('mart_validated_games') }} where status = 'final' and game_kind <> 'exhibition'
)
select m.season, m.poll_type, m.poll_date, m.team_id, m.team, m.rank, m.prev_rank, m.places_gained, m.move,
       s.game_id, s.game_date_local, s.opponent, o.rank as opponent_rank,
       case when s.neutral_site then 'neutral' else s.side end as site, coalesce(s.neutral_site, false) as neutral_site,
       s.home_team, s.away_team, s.team_score, s.opponent_score,
       case when s.team_score > s.opponent_score then 'W' else 'L' end as result
from movers m
join polls p on p.season = m.season and p.poll_type = m.poll_type and p.poll_date = m.poll_date
join sides s on s.season = m.season and s.team_id = m.team_id
  and s.game_date_local >= p.prev_poll_date and s.game_date_local < m.poll_date
left join prev_ranks o on o.season = m.season and o.poll_type = m.poll_type and o.poll_date = p.prev_poll_date and o.team_id = s.opponent_id
