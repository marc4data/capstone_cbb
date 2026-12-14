{{ config(materialized='incremental', unique_key='play_id', incremental_strategy='merge', on_schema_change='append_new_columns',
    cluster_by=['season', 'game_date']) }}
{{ guard_full_refresh() }}
select * from {{ ref('stg_cbbd__plays') }}
{% if is_incremental() %}
where game_date >= {{ incremental_floor() }}
{% endif %}
