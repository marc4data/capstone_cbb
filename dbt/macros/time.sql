{#- FR-32: every stored time is UTC. Game-local time (for "weekend" and "Monday") is derived HERE and nowhere else,
    from var game_tz (US/Eastern). -#}
{% macro utc_ts(expr) -%}
    convert_timezone('UTC', to_timestamp_tz({{ expr }}))::timestamp_ntz
{%- endmacro %}

{% macro game_tz() -%}
    {{ var('game_tz') }}
{%- endmacro %}

{% macro to_game_local(utc_ntz) -%}
    convert_timezone('UTC', '{{ var("game_tz") }}', {{ utc_ntz }})
{%- endmacro %}

{#- The date "today" means for content: today in the game time zone, or var as_of_date. -#}
{% macro as_of_date() -%}
    {%- if var('as_of_date', none) -%}'{{ var('as_of_date') }}'::date{%- else -%}{{ to_game_local('sysdate()') }}::date{%- endif -%}
{%- endmacro %}

{#- The Monday of the week a date falls in (ISO weeks), used as the ranking_week_start calendar key (FR-37). -#}
{% macro week_start(date_expr) -%}
    dateadd(day, 1 - dayofweekiso({{ date_expr }}), {{ date_expr }})
{%- endmacro %}

{#- R-052: the Pacific calendar day. Posts that cover "yesterday" or "Saturday" name the day the games were played on the West
    Coast, where the late games end, so this is the one place that conversion lives (FR-32: stored times stay UTC). -#}
{% macro to_pacific(utc_ntz) -%}
    convert_timezone('UTC', 'America/Los_Angeles', {{ utc_ntz }})
{%- endmacro %}

{#- Today in Pacific time, or var as_of_date. -#}
{% macro pacific_today() -%}
    {%- if var('as_of_date', none) -%}'{{ var('as_of_date') }}'::date{%- else -%}{{ to_pacific('sysdate()') }}::date{%- endif -%}
{%- endmacro %}
