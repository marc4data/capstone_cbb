{{ config(severity='warn', tags=['quarantine', 'R-006-finding-2']) }}
{#- A final game needs both team lines and at least one player line (R-006 finding 2). The game is quarantined (see quarantine_games);
    the test warns so a known source gap does not stop the daily run. -#}
{{ rule_final_without_box_score() }}
