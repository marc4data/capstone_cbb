{{ config(materialized='view', schema='staging') }}
{#- AG-02 input: a player's points in a game against his own average and spread over the games BEFORE it in the season
    (as of that game, never including it). Exhibitions are excluded (DQ-04). -#}
with games as (
    select pg.game_id, pg.team_id, pg.athlete_id, pg.season, pg.game_date, pg.points
    from {{ ref('fct_player_game') }} pg
    join {{ ref('fct_game') }} g on g.game_id = pg.game_id
    where g.game_kind <> 'exhibition' and pg.minutes > 0
),
as_of as (
    select *,
           avg(points)    over (partition by season, athlete_id order by game_date, game_id rows between unbounded preceding and 1 preceding) as prior_mean,
           stddev(points) over (partition by season, athlete_id order by game_date, game_id rows between unbounded preceding and 1 preceding) as prior_stddev,
           count(*)       over (partition by season, athlete_id order by game_date, game_id rows between unbounded preceding and 1 preceding) as prior_games
    from games
)
select game_id, team_id, athlete_id, season, game_date, points, prior_mean, prior_stddev, prior_games,
       case when prior_games >= {{ var('z_min_prior_games') }} then {{ zscore('points', 'prior_mean', 'prior_stddev') }} end as points_z
from as_of
