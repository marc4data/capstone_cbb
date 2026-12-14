{% snapshot snap_player_season %}
{{ config(unique_key="season || '-' || team_id || '-' || athlete_id", strategy='check',
          check_cols=['games', 'starts', 'minutes', 'points', 'assists', 'steals', 'blocks', 'turnovers', 'fouls', 'rebounds', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta']) }}
{#- R-020 finding 5: the API overwrites a player's season totals daily. Each change opens a new version here, so a game can be
    compared with the season average AS OF that game (valid_from <= game time < valid_to). -#}
select season, team_id, athlete_id, player_name, position, team, conference,
       games, starts, minutes, points, assists, steals, blocks, turnovers, fouls, rebounds, fgm, fga, fg3m, fg3a, ftm, fta,
       usage, offensive_rating, defensive_rating, net_rating, effective_fg_pct, true_shooting_pct
from {{ ref('stg_cbbd__player_seasons') }}
{% endsnapshot %}
