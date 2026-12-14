{{ config(severity='error', tags=['DQ-01']) }}
select game_id, 'game_missing_from_neither_list' as rule_failed, 'in fct_game but in neither mart_validated_games nor quarantine_games' as detail
from {{ ref('fct_game') }}
where game_id not in (select game_id from {{ ref('mart_validated_games') }})
  and game_id not in (select game_id from {{ ref('quarantine_games') }})
