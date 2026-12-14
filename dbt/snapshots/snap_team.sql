{% snapshot snap_team %}
{{ config(unique_key='team_id', strategy='check', check_cols=['school', 'display_name', 'abbreviation', 'conference_id', 'conference']) }}
{#- FR-33: one row per team (latest season in `teams`); a changed conference or name closes the old row and opens a new one. -#}
select team_id, school, display_name, abbreviation, conference_id, conference
from {{ ref('stg_cbbd__teams') }}
qualify row_number() over (partition by team_id order by season desc) = 1
{% endsnapshot %}
