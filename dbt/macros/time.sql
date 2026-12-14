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
