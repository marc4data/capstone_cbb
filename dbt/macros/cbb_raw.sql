{#- The relation for a raw Iceberg table. Normally the source; the quality-gate demonstration swaps named tables for
    scratch copies with --vars '{scratch_tables: [games_players]}' (never the real raw tables are touched). -#}
{% macro cbb_raw(name) -%}
    {%- if name in var('scratch_tables', []) -%}
        {{ target.database }}.{{ env_var('DBT_SCHEMA_SCRATCH') }}."raw_{{ name }}"
    {%- else -%}
        {{ source('cbbd', name) }}
    {%- endif -%}
{%- endmacro %}

{#- One row per natural key: the latest `_loaded_at_utc` (FR-30). -#}
{% macro latest_raw(name, keys) -%}
    select * from {{ cbb_raw(name) }}
    qualify row_number() over (partition by {{ keys | join(', ') }} order by "_loaded_at_utc" desc) = 1
{%- endmacro %}
