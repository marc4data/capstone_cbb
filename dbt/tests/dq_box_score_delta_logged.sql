{{ config(severity='warn', tags=['DQ-05']) }}
{#- DQ-05 log: every team line whose players do not add up to the team, with the delta, whether or not a TEAM line explains it.
    Only the unexplained ones are quarantined (dq_box_score_sum). -#}
select game_id, 'box_score_delta_logged' as rule_failed,
       'team ' || team_id || ' delta excluding TEAM line ' || delta_excl_team || ', including ' || delta_incl_team as detail
from {{ ref('int_box_score_deltas') }}
where delta_excl_team <> 0
