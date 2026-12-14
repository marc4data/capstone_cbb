{#- FR-33: SCD2 team dimension from the snapshot; dbt's validity columns under their FR names. -#}
select team_id, school, display_name, abbreviation, conference_id, conference,
       dbt_valid_from as valid_from, dbt_valid_to as valid_to, dbt_valid_to is null as is_current
from {{ ref('snap_team') }}
