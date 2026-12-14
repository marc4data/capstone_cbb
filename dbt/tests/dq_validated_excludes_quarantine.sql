{{ config(severity='error', tags=['DQ-01']) }}
{#- The gate itself: no game in mart_validated_games may be quarantined. -#}
select v.game_id, 'validated_contains_quarantined' as rule_failed, q.rule_failed as detail
from {{ ref('mart_validated_games') }} v
join {{ ref('quarantine_games') }} q on q.game_id = v.game_id
