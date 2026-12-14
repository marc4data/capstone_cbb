{{ config(materialized='incremental', unique_key=['game_id', 'team_id'], incremental_strategy='merge', on_schema_change='append_new_columns') }}
{{ guard_full_refresh() }}
select * from {{ ref('stg_cbbd__team_games') }}
{% if is_incremental() %}
where game_date >= {{ incremental_floor() }}
{% endif %}
