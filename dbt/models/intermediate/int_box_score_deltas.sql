{{ config(materialized='view', schema='staging') }}
{#- DQ-05: per team per game, team points against the sum of its players' points. A `TEAM` pseudo-player line (the box score's
    team-level row) is counted separately, so it can explain a delta. -#}
with players as (
    select game_id, team_id,
           sum(case when upper(coalesce(player_name, 'TEAM')) <> 'TEAM' and athlete_id is not null then points end) as player_points,
           sum(case when upper(coalesce(player_name, '')) = 'TEAM' or athlete_id is null then points end) as team_line_points
    from {{ ref('stg_cbbd__player_games') }}
    group by 1, 2
)
select t.game_id, t.team_id, t.game_date, t.points as team_points, p.player_points, p.team_line_points,
       {{ box_score_delta('t.points', 'p.player_points', 'p.team_line_points') }}           as delta_excl_team,
       {{ box_score_delta_incl_team('t.points', 'p.player_points', 'p.team_line_points') }} as delta_incl_team
from {{ ref('stg_cbbd__team_games') }} t
join players p on p.game_id = t.game_id and p.team_id = t.team_id
