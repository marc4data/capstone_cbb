{% snapshot snap_player %}
{{ config(unique_key='athlete_id', strategy='check', check_cols=['player_name', 'position', 'team_id', 'conference']) }}
{#- FR-33: one row per player (latest season, latest team); a name, position or team/conference change keeps both versions. -#}
select athlete_id, player_name, position, team_id, team, conference
from {{ ref('stg_cbbd__player_seasons') }}
qualify row_number() over (partition by athlete_id order by season desc, games desc) = 1
{% endsnapshot %}
