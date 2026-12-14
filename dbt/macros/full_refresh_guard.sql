{#- FR-38: a full refresh of an incremental fact must be asked for explicitly. Call at the top of every incremental fact. -#}
{% macro guard_full_refresh() -%}
    {%- if flags.FULL_REFRESH and not var('allow_full_refresh', false) -%}
        {{ exceptions.raise_compiler_error("Refusing --full-refresh of " ~ this ~ ": it rebuilds an incremental fact from scratch. Pass --vars '{allow_full_refresh: true}' if you mean it (FR-38).") }}
    {%- endif -%}
{%- endmacro %}

{#- The incremental window (FR-34): the latest game_date already in the fact, less the look-back. -#}
{% macro incremental_floor() -%}
    (select dateadd(day, -{{ var('lookback_days') }}, coalesce(max(game_date), '1900-01-01'::date)) from {{ this }})
{%- endmacro %}
