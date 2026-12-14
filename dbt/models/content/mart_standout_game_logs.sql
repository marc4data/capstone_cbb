{#- R-044: for each standout player, every game of the season so far that counts for the z-score, with the mean and standard
    deviation of the games BEFORE it (as of that game), and the standout game marked. One row per candidate_id and game. -#}
with standouts as (
    select candidate_id, game_id, athlete_id, player_name, team from {{ ref('mart_standout_games') }} where candidate_type = 'player_game'
)
select s.candidate_id, s.athlete_id, s.player_name, s.team, z.game_id, pg.game_date_local, pg.opponent, z.points, z.minutes,
       round(z.prior_mean, 2) as mean_before, round(z.prior_stddev, 2) as sd_before, z.prior_games,
       z.game_id = s.game_id as is_standout
from standouts s
join {{ ref('int_player_games_z_scored') }} z on z.athlete_id = s.athlete_id
  and z.season = (select max(season) from {{ ref('mart_validated_games') }} where status = 'final')
join {{ ref('mart_validated_player_games') }} pg on pg.game_id = z.game_id and pg.team_id = z.team_id and pg.athlete_id = z.athlete_id
