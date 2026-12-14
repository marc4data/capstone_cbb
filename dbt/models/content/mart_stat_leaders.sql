{#- Season-to-date per-game leaders (current season): points, rebounds, assists, three-pointers made, true shooting.
    A player needs games >= content.leaders.min_games_share of his team's games; true shooting also needs content.leaders.min_ts_attempts.
    Exhibitions never count; games against non-D1 opponents count only if content.include_non_d1 (R-031). One row per category and player; tied values share a
    leader_rank (R-040), so a category can hold more than top_n rows. -#}
{% set c = var('content') %}{% set l = c['leaders'] %}
with season as (select max(season) as s from {{ ref('mart_validated_games') }} where status = 'final'),
lines as (
    select pg.* from {{ ref('mart_validated_player_games') }} pg
    where pg.season = (select s from season) and pg.game_status = 'final' and pg.game_kind <> 'exhibition' and pg.minutes > 0
      and (pg.opponent_is_d1 or {{ c['include_non_d1'] }})
),
team_games as (
    select tg.team_id, count(*) as team_games
    from {{ ref('mart_validated_team_games') }} tg
    where tg.season = (select s from season) and tg.game_status = 'final' and tg.game_kind <> 'exhibition'
      and (tg.opponent_is_d1 or {{ c['include_non_d1'] }})
    group by 1
),
players as (
    select l.season, l.athlete_id, l.team_id, max(l.player_name) as player_name, count(*) as games, t.team_games,
           sum(l.points) / count(*) as points, sum(l.rebounds) / count(*) as rebounds, sum(l.assists) / count(*) as assists,
           sum(l.fg3m) / count(*) as fg3m,
           sum(l.points) / nullif(2 * (sum(l.fga) + 0.44 * sum(l.fta)), 0) as true_shooting,
           sum(l.minutes) / count(*) as minutes, sum(l.fgm) / nullif(sum(l.fga), 0) as fg_share,
           sum(l.fga) + 0.44 * sum(l.fta) as ts_attempts, max(l.game_date_local) as last_game_date
    from lines l join team_games t on t.team_id = l.team_id
    group by l.season, l.athlete_id, l.team_id, t.team_games
    having count(*) >= {{ l['min_games_share'] }} * t.team_games
       and l.team_id in (select team_id from {{ ref('stg_cbbd__teams') }} where season = (select s from season))   -- Division I teams only: a school outside `teams` has no season to compare
),
unpivoted as (
    select 'points_per_game' as category, * , points as value from players
    union all select 'rebounds_per_game', *, rebounds from players
    union all select 'assists_per_game', *, assists from players
    union all select 'threes_made_per_game', *, fg3m from players
    union all select 'true_shooting_pct', *, true_shooting from players where ts_attempts >= {{ l['min_ts_attempts'] }}
)
select u.category, rank() over (partition by u.category order by u.value desc) as leader_rank,
       u.season, u.athlete_id, u.player_name, u.team_id, tm.school as team, u.games, u.team_games, round(u.value, 3) as value,
       u.last_game_date as as_of_game_date,
       -- R-044: the same player's other numbers, so a post about one category can show all of them
       round(u.minutes, 1) as mpg, round(u.points, 1) as ppg, round(u.rebounds, 1) as rpg, round(u.assists, 1) as apg,
       round(u.fg3m, 1) as threes_pg, round(u.fg_share, 3) as fg_pct, round(u.true_shooting, 3) as ts_pct
from unpivoted u
left join (select team_id, school from {{ ref('stg_cbbd__teams') }} qualify row_number() over (partition by team_id order by season desc) = 1) tm
  on tm.team_id = u.team_id
qualify leader_rank <= {{ l['top_n'] }}
