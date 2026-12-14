{{ config(materialized='view', schema='staging') }}
{#- AG-02 input: a player's points in a game against his own average and spread over the games BEFORE it in the season
    (as of that game, never including it). Reads validated lines only (FR-36). Exhibitions are excluded (DQ-04); games
    against a non-Division I opponent are excluded unless content.include_non_d1 (R-031). -#}
with games as (
    select game_id, team_id, athlete_id, season, game_date, points, minutes
    from {{ ref('mart_validated_player_games') }}
    where game_kind <> 'exhibition' and minutes > 0
      and (opponent_is_d1 or {{ var('content')['include_non_d1'] }})
),
as_of as (
    select *,
           avg(points)    over (partition by season, athlete_id order by game_date, game_id rows between unbounded preceding and 1 preceding) as prior_mean,
           stddev(points) over (partition by season, athlete_id order by game_date, game_id rows between unbounded preceding and 1 preceding) as prior_stddev,
           count(*)       over (partition by season, athlete_id order by game_date, game_id rows between unbounded preceding and 1 preceding) as prior_games
    from games
)
select game_id, team_id, athlete_id, season, game_date, points, minutes, prior_mean, prior_stddev, prior_games,
       case when prior_games >= {{ var('z_min_prior_games') }} then {{ zscore('points', 'prior_mean', 'prior_stddev') }} end as points_z
from as_of
