{{ config(tags=['gate']) }}
{#- The only games the content marts may read (FR-36): every game with no quarantining failure. Exhibitions are filtered, not
    failed (DQ-04): they stay here, flagged, and leaders/standouts exclude them. Quarantined games are listed in
    quarantine_games with the rule. -#}
select g.*
from {{ ref('fct_game') }} g
where g.game_id not in (select game_id from {{ ref('quarantine_games') }})
