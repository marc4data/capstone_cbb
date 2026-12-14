{{ config(severity='error', tags=['quarantine', 'DQ-02']) }}
{#- DQ-02: plays and stat lines must belong to a game; a game must have at least one team the teams endpoint knows (a game
    against a non-D1 school is fine, a game between two unknown teams is not). Quarantines the game. -#}
{{ rule_relationships() }}
