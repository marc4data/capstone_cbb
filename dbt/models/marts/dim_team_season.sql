{#- FR-33: a team's conference in each season, from the teams endpoint (one row per team per season). A conference change across
    seasons shows as two rows. Non-D1 opponents are not in `teams`; they appear in fct_game with home_is_d1 / away_is_d1 false. -#}
select team_id, season, school, conference_id, conference,
       lag(conference) over (partition by team_id order by season) as previous_conference,
       conference is distinct from lag(conference) over (partition by team_id order by season) and lag(conference) over (partition by team_id order by season) is not null as changed_conference
from {{ ref('stg_cbbd__teams') }}
