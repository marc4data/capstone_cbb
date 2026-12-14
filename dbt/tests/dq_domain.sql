{{ config(severity='error', tags=['quarantine', 'DQ-03']) }}
{#- DQ-03: status, game kind and play period must come from the accepted lists. Quarantines the game. -#}
{{ rule_domain() }}
