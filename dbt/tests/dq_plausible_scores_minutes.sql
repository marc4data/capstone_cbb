{{ config(severity='warn', tags=['quarantine', 'DQ-06']) }}
{#- DQ-06: a final score and a player's minutes must lie in the configured range (dbt_project.yml vars). Quarantines the game. -#}
{{ rule_implausible_score_or_minutes() }}
