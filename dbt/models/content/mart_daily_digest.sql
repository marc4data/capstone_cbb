{#- R-053: yesterday's finals, for the daily digest. One row per final game of the last content.digest.days days, by Pacific game date
    (the day the game was played on the West Coast, a TBD start keeps its listed date). Reads validated games only (FR-36). Exhibitions
    never count; games against a non-D1 opponent count only if content.include_non_d1 (R-031).
    matchup_score is the same score the upcoming mart uses (config content.matchup_score), computed after the game, with the line the
    game had and the ranks of the last polls published on or before the game's date. is_upset: the consensus underdog won, by a favourite's
    spread of at least content.upset.min_spread. top_scorer: the game's top scorer from validated box scores. -#}
{% set c = var('content') %}{% set m = c['matchup_score'] %}
with today as (select {{ pacific_today() }} as d),
games as (
    select g.*, iff(g.start_time_tbd, g.game_date_local, {{ to_pacific('g.tipoff_utc') }}::date) as game_date_pt
    from {{ ref('mart_validated_games') }} g
    where g.status = 'final' and g.game_kind <> 'exhibition' and g.home_points is not null and g.away_points is not null
      and ((g.home_is_d1 and g.away_is_d1) or {{ c['include_non_d1'] }})
),
window_games as (
    select games.* from games, today
    where games.game_date_pt >= dateadd(day, -{{ c['digest']['days'] }}, today.d) and games.game_date_pt < today.d
),
ratings as (
    select r.team_id, r.season, percent_rank() over (partition by r.season order by r.net_rating) as net_pct
    from {{ ref('stg_cbbd__adjusted_ratings') }} r
),
game_polls as (
    select g.game_id, cal.poll_type, max(cal.poll_date) as poll_date
    from window_games g join {{ ref('dim_ranking_calendar') }} cal on cal.season = g.season and cal.poll_date <= g.game_date_pt
    group by 1, 2
),
ranks as (
    select gp.game_id, gp.poll_type, r.team_id, r.rank
    from game_polls gp
    join window_games g on g.game_id = gp.game_id
    join {{ ref('stg_cbbd__rankings') }} r on r.season = g.season and r.poll_type = gp.poll_type and r.poll_date_utc::date = gp.poll_date
    where r.rank is not null
),
typical as (
    select season, median(1 - least(abs(consensus_spread), {{ m['spread_cap'] }}) / {{ m['spread_cap'] }}) as median_closeness
    from {{ ref('mart_validated_games') }}
    where consensus_spread is not null and game_kind <> 'exhibition'
    group by season
),
top_scorers as (
    select pg.game_id, pg.player_name as top_scorer, pg.points as top_scorer_points,
           case when pg.is_home then g.home_team else g.away_team end as top_scorer_team
    from {{ ref('mart_validated_player_games') }} pg
    join window_games g on g.game_id = pg.game_id
    qualify row_number() over (partition by pg.game_id order by pg.points desc, pg.athlete_id) = 1
),
scored as (
    select g.game_id, g.season, g.game_date_pt, g.home_team, g.away_team, g.home_points, g.away_points,
           abs(g.home_points - g.away_points) as margin,
           iff(g.home_points > g.away_points, g.home_team, g.away_team) as winner,
           iff(g.home_points > g.away_points, g.away_team, g.home_team) as loser,
           hp.rank as home_ap_rank, ap.rank as away_ap_rank, hc.rank as home_coaches_rank, ac.rank as away_coaches_rank,
           g.consensus_spread, g.consensus_spread is not null as has_line, g.neutral_site, g.conference_game,
           coalesce(g.n_books, 0) > 0 and abs(g.consensus_spread) >= {{ c['upset']['min_spread'] }}
               and ((g.consensus_spread < 0 and g.away_winner) or (g.consensus_spread > 0 and g.home_winner)) as is_upset,
           abs(g.consensus_spread) as upset_spread_raw,
           (coalesce(hr.net_pct, 0) + coalesce(ar.net_pct, 0)) / 2 as strength,
           case when g.consensus_spread is null then coalesce(typ.median_closeness, 0.5) else 1 - least(abs(g.consensus_spread), {{ m['spread_cap'] }}) / {{ m['spread_cap'] }} end as closeness,
           ((coalesce(hp.rank, hc.rank) is not null)::int + (coalesce(ap.rank, ac.rank) is not null)::int) / 2.0 as ranked,
           ts.top_scorer, ts.top_scorer_team, ts.top_scorer_points
    from window_games g
    left join ratings hr on hr.team_id = g.home_team_id and hr.season = g.season
    left join ratings ar on ar.team_id = g.away_team_id and ar.season = g.season
    left join ranks hp on hp.game_id = g.game_id and hp.poll_type = 'AP Top 25' and hp.team_id = g.home_team_id
    left join ranks ap on ap.game_id = g.game_id and ap.poll_type = 'AP Top 25' and ap.team_id = g.away_team_id
    left join ranks hc on hc.game_id = g.game_id and hc.poll_type = 'Coaches Poll' and hc.team_id = g.home_team_id
    left join ranks ac on ac.game_id = g.game_id and ac.poll_type = 'Coaches Poll' and ac.team_id = g.away_team_id
    left join typical typ on typ.season = g.season
    left join top_scorers ts on ts.game_id = g.game_id
)
select s.game_id, s.game_date_pt, s.home_team, s.away_team, s.home_points, s.away_points, s.margin, s.winner, s.loser,
       s.home_ap_rank, s.away_ap_rank, s.home_coaches_rank, s.away_coaches_rank, s.consensus_spread, s.has_line,
       s.is_upset, iff(s.is_upset, s.upset_spread_raw, null) as upset_spread, s.matchup_score,
       row_number() over (partition by s.game_date_pt order by s.matchup_score desc, s.game_id) as day_rank,   -- 1 is the day's best game
       s.neutral_site, s.conference_game, s.top_scorer, s.top_scorer_team, s.top_scorer_points
from (
    select *, round(100 * ({{ m['w_strength'] }} * strength + {{ m['w_closeness'] }} * closeness + {{ m['w_ranked'] }} * ranked), 1) as matchup_score
    from scored
) s
