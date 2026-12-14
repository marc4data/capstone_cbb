{{ config(tags=['gate']) }}
select tg.*, g.game_kind, g.status as game_status, g.game_date_local,
       case when tg.team_id = g.home_team_id then g.away_is_d1 else g.home_is_d1 end as opponent_is_d1
from {{ ref('fct_team_game') }} tg
join {{ ref('mart_validated_games') }} g on g.game_id = tg.game_id
