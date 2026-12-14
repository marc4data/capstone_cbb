{#- The quality-gate rules (DQ section of REQUIREMENTS.md). ONE definition each: the singular tests in tests/ select from these
    macros (so a failure is a named test with stored failing rows), and models/quarantine/quarantine_games.sql unions the same
    macros (so mart_validated_games excludes exactly the games the tests flag). Every rule returns
    game_id, rule_failed, detail. -#}

{#- DQ-05: the points delta between a team's box-score line and its players, allowing a TEAM pseudo-player.
    delta_excl_team: team points minus the real players. delta_incl_team: ... minus the real players AND any TEAM line.
    Warn and log whenever delta_excl_team is not 0; quarantine only when delta_incl_team (nothing explains it) is not 0. -#}
{% macro box_score_delta(team_points, player_points, team_line_points) -%}
    ({{ team_points }} - coalesce({{ player_points }}, 0))
{%- endmacro %}

{% macro box_score_delta_incl_team(team_points, player_points, team_line_points) -%}
    ({{ team_points }} - coalesce({{ player_points }}, 0) - coalesce({{ team_line_points }}, 0))
{%- endmacro %}

{% macro zscore(value, mean, stddev) -%}
    ({{ value }} - {{ mean }}) / nullif({{ stddev }}, 0)
{%- endmacro %}

{% macro rule_final_without_box_score() -%}
    select g.game_id, 'final_without_box_score' as rule_failed,
           'team lines ' || coalesce(t.n, 0) || ', player lines ' || coalesce(p.n, 0) as detail
    from {{ ref('stg_cbbd__games') }} g
    left join (select game_id, count(*) n from {{ ref('stg_cbbd__team_games') }} group by 1) t on t.game_id = g.game_id
    left join (select game_id, count(*) n from {{ ref('stg_cbbd__player_games') }} group by 1) p on p.game_id = g.game_id
    where g.status = 'final' and (coalesce(t.n, 0) < 2 or coalesce(p.n, 0) = 0)
{%- endmacro %}

{% macro rule_box_score_sum() -%}
    select game_id, 'box_score_sum' as rule_failed,
           'team ' || team_id || ': team points ' || team_points || ', player points ' || coalesce(player_points, 0) ||
           ', TEAM line ' || coalesce(team_line_points, 0) || ', delta ' || delta_incl_team as detail
    from {{ ref('int_box_score_deltas') }}
    where delta_incl_team <> 0
{%- endmacro %}

{% macro rule_implausible_score_or_minutes() -%}
    select game_id, 'implausible_score' as rule_failed, 'home ' || coalesce(home_points::string, 'null') || ', away ' || coalesce(away_points::string, 'null') as detail
    from {{ ref('stg_cbbd__games') }}
    where status = 'final'
      and (home_points is null or away_points is null
           or home_points not between {{ var('min_team_points') }} and {{ var('max_team_points') }}
           or away_points not between {{ var('min_team_points') }} and {{ var('max_team_points') }})
    union all
    select game_id, 'implausible_minutes', 'player ' || coalesce(athlete_id::string, 'null') || ' played ' || minutes || ' minutes'
    from {{ ref('stg_cbbd__player_games') }}
    where minutes < 0 or minutes > {{ var('max_player_minutes') }}
{%- endmacro %}

{% macro rule_domain() -%}
    select game_id, 'game_status_domain' as rule_failed, 'status ' || coalesce(status, 'null') as detail
    from {{ ref('stg_cbbd__games') }}
    where status is null or status not in ({{ "'" ~ var('game_statuses') | join("','") ~ "'" }})
    union all
    select game_id, 'game_kind_domain', 'season_type ' || coalesce(season_type, 'null') || ', game_type ' || coalesce(game_type_code, 'null')
    from {{ ref('stg_cbbd__games') }}
    where game_kind is null
    union all
    select game_id, 'play_period_domain', 'period ' || coalesce(period::string, 'null') || ' (' || count(*) || ' plays)'
    from {{ ref('stg_cbbd__plays') }}
    where period_label is null or period < 1
    group by game_id, period
{%- endmacro %}

{% macro rule_relationships() -%}
    select game_id, 'plays_without_game' as rule_failed, count(*) || ' plays have no game' as detail
    from {{ ref('stg_cbbd__plays') }} where game_id not in (select game_id from {{ ref('stg_cbbd__games') }}) group by game_id
    union all
    select game_id, 'team_lines_without_game', count(*) || ' team lines have no game'
    from {{ ref('stg_cbbd__team_games') }} where game_id not in (select game_id from {{ ref('stg_cbbd__games') }}) group by game_id
    union all
    select game_id, 'player_lines_without_game', count(*) || ' player lines have no game'
    from {{ ref('stg_cbbd__player_games') }} where game_id not in (select game_id from {{ ref('stg_cbbd__games') }}) group by game_id
    union all
    select game_id, 'game_without_known_team', 'neither home ' || home_team_id || ' nor away ' || away_team_id || ' is in teams'
    from {{ ref('stg_cbbd__games') }}
    where home_team_id not in (select team_id from {{ ref('stg_cbbd__teams') }}) and away_team_id not in (select team_id from {{ ref('stg_cbbd__teams') }})
{%- endmacro %}
