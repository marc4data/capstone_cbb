{#- One schema per layer, named in .env (DBT_SCHEMA_STAGING, _SNAPSHOTS, _MARTS, _QUARANTINE), so BOOTCAMP stays tidy and
    the names are not in code. A model's `+schema: staging` resolves to env DBT_SCHEMA_STAGING exactly (no prefix). -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ env_var('DBT_SCHEMA_' ~ (custom_schema_name | trim | upper)) }}
    {%- endif -%}
{%- endmacro %}
