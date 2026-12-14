{#- Two kinds of candidate from the last window_days (game_tz dates): `player_game` (enough points, and a points z-score against
    the player's own season average as of that game; the top max_player_games by z) and `team_upset` (the consensus underdog won). Exhibitions never count; games against non-D1 opponents count
    only if content.include_non_d1 (R-031). One row per candidate_id. -#}
{% set c = var('content') %}{% set s = c['standout'] %}
with today as (select {{ as_of_date() }} as d),
players as (
    select 'player_game' as candidate_type, 'p-' || z.game_id || '-' || z.team_id || '-' || z.athlete_id as candidate_id,
           z.game_id, g.game_date_local, z.team_id, z.athlete_id, pg.player_name,
           case when pg.is_home then g.home_team else g.away_team end as team, pg.opponent,
           z.points, z.minutes, z.prior_mean as season_avg_before, z.prior_stddev as season_sd_before, z.prior_games, z.points_z,
           null::float as spread, null::int as team_score, null::int as opponent_score
    from {{ ref('int_player_games_z_scored') }} z
    join {{ ref('mart_validated_player_games') }} pg on pg.game_id = z.game_id and pg.team_id = z.team_id and pg.athlete_id = z.athlete_id
    join {{ ref('mart_validated_games') }} g on g.game_id = z.game_id, today
    where z.points >= {{ s['min_points'] }} and z.points_z >= {{ s['min_points_z'] }} and z.minutes >= {{ s['min_minutes'] }} and z.prior_games >= {{ s['min_prior_games'] }}
      and g.status = 'final' and g.game_date_local > dateadd(day, -{{ s['window_days'] }}, today.d) and g.game_date_local <= today.d
    qualify row_number() over (order by z.points_z desc, z.points desc, z.game_id, z.athlete_id) <= {{ s['max_player_games'] }}
),
upsets as (
    select 'team_upset' as candidate_type, 'u-' || g.game_id as candidate_id, g.game_id, g.game_date_local,
           case when g.consensus_spread < 0 then g.away_team_id else g.home_team_id end as team_id,
           null::bigint as athlete_id, null::string as player_name,
           case when g.consensus_spread < 0 then g.away_team else g.home_team end as team,
           case when g.consensus_spread < 0 then g.home_team else g.away_team end as opponent,
           null::int as points, null::int as minutes, null::float as season_avg_before, null::float as season_sd_before,
           null::int as prior_games, null::float as points_z,
           abs(g.consensus_spread) as spread,
           case when g.consensus_spread < 0 then g.away_points else g.home_points end as team_score,
           case when g.consensus_spread < 0 then g.home_points else g.away_points end as opponent_score
    from {{ ref('mart_validated_games') }} g, today
    where g.status = 'final' and g.game_kind <> 'exhibition' and g.n_books > 0
      and abs(g.consensus_spread) >= {{ c['upset']['min_spread'] }}
      and ((g.consensus_spread < 0 and g.away_winner) or (g.consensus_spread > 0 and g.home_winner))
      and ((g.home_is_d1 and g.away_is_d1) or {{ c['include_non_d1'] }})
      and g.game_date_local > dateadd(day, -{{ s['window_days'] }}, today.d) and g.game_date_local <= today.d
)
select * from players
union all select * from upsets
