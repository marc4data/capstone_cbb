{{ config(tags=['gate']) }}
{#- Player box-score lines of validated games only, with what content rules need to know about the game (FR-36). -#}
select pg.*, g.game_kind, g.status as game_status, g.game_date_local, g.home_team_id, g.away_team_id,
       pg.team_id = g.home_team_id as is_home,
       case when pg.team_id = g.home_team_id then g.away_is_d1 else g.home_is_d1 end as opponent_is_d1,
       case when pg.team_id = g.home_team_id then g.away_team_id else g.home_team_id end as opponent_id,
       case when pg.team_id = g.home_team_id then g.away_team else g.home_team end as opponent
from {{ ref('fct_player_game') }} pg
join {{ ref('mart_validated_games') }} g on g.game_id = pg.game_id
