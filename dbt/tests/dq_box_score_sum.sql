{{ config(severity='warn', tags=['quarantine', 'DQ-05']) }}
{#- DQ-05: player points must equal team points, tolerance 0, allowing a TEAM pseudo-player line. A delta that no TEAM line explains
    quarantines the game. Warn, not error: the daily run keeps going and the delta is in `detail`. -#}
{{ rule_box_score_sum() }}
