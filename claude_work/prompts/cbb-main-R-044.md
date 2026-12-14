# cbb-main-R-044 — Agent v2: posts carry a graphic built from the data; rejected posts free their slot; prompt v2

**Session:** `main` · **Request:** R-044 (with R-046) · **Requirements:** AG-02 to AG-09 (AG-09 is new, read it)
**Estimated run time:** 35–70 minutes. That is R-010's 22 minutes, plus five renderers and two new marts.
**CBBD API calls: zero. Claude calls:** one regenerated sample set plus one live run per series, nothing more.
**Run after R-043.**

Read `CLAUDE.md` first, then the R-010 report (its findings and the "Posts flagged on reading" table), then REQUIREMENTS.md
AG-05 and AG-09.

## What Marc asked for (2026-12-14, verbatim)

> "for slate stack the games into something more tabular and easier to read down. Movers should probably include noteable
> outcomes tied to the big jumbs (e.g. who did Virginia lose to to jump from 2 to 11). Leaders, again more tabular, make it
> easier for the end-user can compare the data points. I would include other metrics beyond the one the post is about so
> that it provides more context about overall contribution of the players mentioned. Standouts....can we incorporate some
> line graphs with +/- 1 or 2 stdev marked as guidelines? Slate should show the major games of the day in a classic slate
> format (timeline on x, where to watch on Y)...and have a good chunk of games for the day. Upcoming should be more tabular
> listing and focused on the best of the best coming up."

And: "fine to remove [the wrong live slate post] as rejected".

## The design rule

**A post is short text plus one graphic. The graphic is rendered from mart rows, never drawn by the LLM.**
- The MCP server renders it inside `queue_post`, from the candidate ids the post cites. Claude cannot attach an arbitrary
  image, and every number in the image comes straight from the data.
- The text still passes the AG-04 validator.
- The tool list stays exactly four.
- Store the image under `data/posts/<post_id>.png` (git-ignored), and keep its path, and a hash of the image, with the
  queue row.
- Add a column to `ops.post_queue` through `setup_snowflake.py`, and add it to REQUIREMENTS AG-05 in the report's
  findings, not in the spec. Cowork updates the spec.
- Pin the rendering library exactly. Use one clean, readable, consistent style across all five: legible at phone size,
  colorblind-safe, with a title, the as-of date and "Data: CollegeBasketballData.com" on each.

## Tasks

1. **Housekeeping.**
   - Reject all five R-010 live rows, each as a human-review action logged with `dag=manual`:
     - `slate`: "'at' for neutral-site games, queued before the R-010 fix" (Marc: "fine to remove as rejected");
     - `movers`: "describes the 12-07 poll; the 12-14 poll has published" (R-043 finding 3);
     - the other three: "text-only v1 format, superseded by the v2 graphic format" (Marc's format request).

     This frees every week-51 slot, so this week's runs can post in the v2 format.
   - Make the weekly dedupe ignore `rejected` rows, so a rejected post frees its slot. Add a test and watch it fail on the
     old key.

2. **The data each format needs**, in content marts and through the allowlist and `get_candidates`:
   - **Movers:** a new mart, `mart_ranking_mover_results`. For each big mover, list the games it played between the two
     polls: the opponent, the opponent's rank, home, away or neutral, the score, and win or loss. For example, Virginia's
     losses between 11-30 and 12-07.
   - **Standouts:** a new mart, `mart_standout_game_logs`. For each standout player, the season's game-by-game points
     with the as-of mean and standard deviation for each game, marking the standout game.
   - **Leaders:** add context columns to `mart_stat_leaders`: games, minutes, points, rebounds, assists, threes made,
     field-goal and true-shooting percentages. A row ranked in one category shows all of them.
   - **Slate:** a day-based view of the slate. For each game day of the coming weekend, the top
     `content.slate.games_per_day` games by `matchup_score`, with tip time (ET) and where to watch. Start at 20 per day,
     set in config.
   - **Upcoming:** the "best of the best". The top `content.upcoming.top_n` (start at 10) by `matchup_score`, with both
     ranks, net ratings, the line and total or "no line yet", and TV.

   The lineage guard must still pass. Every new mart reads only validated data.

3. **The five renderers** (`include/cbb/render/`), one per series, each a pure function from rows to a PNG:
   - **slate:** the classic slate chart. Tip-off time on the x axis, where to watch on the y axis, one block per game,
     labelled with the matchup and ranks. One image per game day. A game with no TV listing goes on a "streaming / other"
     row. It must stay readable with 20 games.
   - **upcoming:** a table with date, tip (ET), matchup with ranks, net ratings, line / total or "no line yet", TV.
   - **leaders:** a table per category with rank, player, team, G, MPG, PPG, RPG, APG, 3PM, FG%, TS%. Highlight the
     column the post is about. Ties share a rank.
   - **standouts:** small multiples, up to 4 players per image. Each panel shows the player's points by game this
     season, the as-of mean line, shaded ±1 SD and ±2 SD bands, and the standout game marked with its value.
   - **movers:** a table of the big moves (team, previous rank → rank, change). Under each team, the results that drove
     it: "L 61–72 vs No. 14 Duke (neutral)".

   Add a test that rebuilds each graphic from fixture rows and checks that it renders and that its numbers come from the
   rows (for example, the table's cell values equal the fixture values). Watch one fail.

4. **Prompt v2** (`include/cbb/agent/prompts/v2`, `agent.prompt_version: v2`).
   - The text now introduces the graphic and adds what it cannot say. For movers, that means naming the result behind
     the biggest move.
   - Fix the R-010 sample-read flags:
     - names and nicknames come only from tool data (choose: forbid nicknames, or carry `mascot` from
       `stg_cbbd__teams`; say why);
     - no unsupported labels ("role players");
     - no off-season language ("bracket-busters");
     - leaders posts name the leader;
     - avoid featuring the same games across series in one week.
   - Keep v1 in the repo.

5. **Samples on v2 (AG-07).** Regenerate from the frozen fixtures, with the new marts added to the fixture: 5 per series,
   each with its graphic in `agent/fixtures/samples/`. Read them and flag anything wrong, odd, dull or hard to read,
   graphics included. Compare with the v1 flags.

6. **Live.** Run each series once live on v2, using the slots freed in task 1. Show each post and its graphic. The
   movers post must use the 12-14 poll and name the results behind its biggest moves.
   - Also add a `--render-only` mode that draws a graphic from live marts without queuing, so Marc can preview a format
     any time.

7. **README.** Add the post format and how to view a post's graphic. Under design decisions (R-046), say that the
   validator checks numbers against the data, not who each number belongs to; human review is the control.

8. **Green.**
   - `dbt build` and `dbt test`, and `pytest -q`.
   - `cbb_weekly_agent` stays paused. `cbb_daily` must stay green: finish before 3:45 AM Pacific, the new 12:00 UTC run
     from R-043, or pause it first.

## Out of scope

The reviewer app (R-011, which will show the graphics), posting to a real platform, REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-044-report.md`. Include:
- the rejected row;
- the slot test;
- the new marts and their row counts;
- **one graphic per series, linked by path** so Cowork and Marc can open them;
- the nickname decision;
- the v1 and v2 flags;
- the live slate post;
- the token totals;
- the red test names;
- the proposed AG-05 column;
- findings.

The last line is the measured clock line. Commit with the ids, including anything Cowork staged (the two notebooks).

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-044
# R-044 — agent v2: a data-built graphic per post (slate chart, tables, ±SD lines, movers with results), prompt v2, slot fix
```
