# cbb-main-R-010 report: the weekly agent, its MCP server, a footnote-checked queue and an action log

Requests R-041, R-010. Requirements AG-01 to AG-08, FR-36, OP-10, OP-20, OP-21, OP-23, NFR-01, section 6 (agent step).
CBBD API calls: 0. Run 2026-12-14, by hand. `cbb_daily` was not paused; dbt was green before 3:45 PM Pacific.

## R-041: a missing line counts as an average line
No line now means the season median closeness of lined games (0.5 if none). `has_line` is kept.
The upcoming top 10 and the slate hold the same games in the same order; only the scores moved.

| # | Date | Game (none has a line) | Before (R-039) | After |
|---|---|---|---|---|
| 1 | 12-20 | Virginia @ UConn | 97.3 | 81.6 |
| 2 | 12-20 | Illinois @ Missouri | 81.8 | 70.8 |
| 3 | 12-19 | NC State @ Ole Miss | 80.8 | 70.1 |
| 4 | 12-20 | Houston @ Florida State | 80.5 | 69.9 |
| 5 | 12-18 | Missouri @ Indiana | 80.2 | 69.7 |
| 6 | 12-19 | DePaul @ St. John's | 80.1 | 69.6 |
| 7 | 12-19 | Gonzaga @ Michigan State | 80.1 | 69.6 |
| 8 | 12-19 | BYU @ San Diego State | 79.8 | 69.4 |
| 9 | 12-19 | Ohio State @ Kansas | 79.6 | 69.2 |
| 10 | 12-19 | Arkansas @ Arizona | 79.3 | 69.0 |

Arizona State @ Oregon State (lined, 67.3) moved from #15 to #14. The standout rule now has two unit tests.

## MCP server (`include/cbb/mcp/`, SDK `mcp==2.3.0`, stdio)
Tools, exactly: `gate_status`, `get_candidates`, `queue_post`, `log_action`. Allowlist: the five content marts and
`ops.pipeline_run_log` (the quarantine share comes from the run's summary); mart age is read from
`information_schema.tables` for an allowed mart. `queue_post` re-checks the gate itself.

Gate rules: `daily_run_missing`, `daily_run_stale` (> 30 h), `quarantine_share_unknown`, `quarantine_share_over_limit`
(> 2%), `mart_stale` (> 30 h).

## Agent (`include/cbb/agent/`)
Model **`claude-sonnet-5-5`** (the class proxy refuses Opus). `anthropic==2.21.0`, prompt version `v1`, platform `x`.
Both SDKs are pinned in `requirements-dev.txt`: the agent runs from `.venv-dev` as a subprocess, like dbt, so Airflow's
environment did not change. The proxy needs an `x-session-id` header, always streams, and ignores `output_config`
(structured output), so the draft comes back through a strict `submit_post` tool.

## Validator rejections seen
Spelled numbers ("Two", "three", "second-ranked"), an unfootnoted "1" or "2", a 291-character post against 280. In unit
tests: a footnote that does not match the mart, wrong month, wrong a.m./p.m., "unbeaten", a superlative with no rank, a
lined-less game without "no line yet", "at" or "hosts" for a neutral-site game.

Two defects found by reading output, both fixed:
1. Posts said "at" or "hosts" for neutral-site games. `mart_weekend_slate` had no `neutral_site` column (added), and no
   rule checked it (added to the validator and the prompt).
2. "ESPN2" and "FS1" were read as unfootnoted numbers. A channel name from the cited row is now ignored.

## Fixtures and samples (AG-07)
`agent/fixtures/`: the five marts (real rows, labelled), `gate.json`, and `samples/` with 5 posts per series, footnotes,
decisions and rejected drafts. Slate and upcoming were regenerated after the two fixes; the other three series were made
before them and cite no games.

Posts flagged on reading:
| Sample | Flag |
|---|---|
| leaders 3 | "2-3 in true shooting" without naming who is first: odd |
| standouts 4 | "Role players took over": nothing in the data says they are role players |
| standouts 5 | "bracket-busters" in December |
| standouts 2, movers 3 | "Tigers", "Cavaliers": nicknames are correct but come from the model, which the prompt forbids |
| movers 3 | the last sentence is hard to follow |
| upcoming 5 | "in nobody's building" echoes the prompt |
| slate 4 | only two games for a weekend watch list |
| slate, upcoming | most samples lean on the same Dec. 20 trio |

## Live run (one per series)
`ops.post_queue`: 5 rows, 5 distinct hashes, all `ready_for_review`.

| Series | Len | Footnotes | Text |
|---|---|---|---|
| leaders | 278 | 7 | The scoring race is razor thin. New Mexico's Jake Hall leads at 27.3 points per game, UCF's Dior Johnson is at 27, and Austin Peay's Zyree Collins is at 26.6 in just 7 games. In assists, Michigan State's Jeremy Fears Jr. averages 9, with TCU's Brock Harding right behind at 8.8. |
| movers | 176 | 7 | AP poll shake-up: St. John's jumped 8 spots to No. 7, the biggest climb of the week. Louisville took the hardest fall, down 11 from 7 to 18. Virginia went from No. 2 to No. 11. |
| slate | 202 | 8 | Dec. 20 watch list: No. 1 Houston at Florida State, 1 p.m. ET on ESPN2. No. 11 Virginia at No. 20 UConn, 3 p.m. ET on ESPN. No. 2 Illinois at Missouri, 7:30 p.m. ET on ESPN2. No line yet on any of them. |
| standouts | 219 | 7 | Cal Baptist 80, Utah 77, as a 13.5-point underdog. Keyshawn Hall went for 40 on Alabama, well above his 18.09 average. Makhai Valentine dropped 30 on Morgan State for George Mason, a guy who had averaged 6.6. Wild week. |
| upcoming | 220 | 8 | Dec. 20 is loaded: No. 1 Houston faces Florida State at 1 p.m. ET, No. 11 Virginia meets No. 20 UConn at 3 p.m. ET, and No. 2 Illinois takes on Missouri at 7:30 p.m. ET. All on neutral courts. No line yet on any of them. |

**The live slate post is wrong** ("at" for three neutral-site games; queued before the fix). Reject it.

`ops.agent_action_log`, 12 rows: `queued` 5 (tokens in 24,274, out 7,167), `duplicate_not_queued` 6 (18,620 / 7,416),
`skipped_data_quality` 1 (0 / 0). Total 42,894 in, 14,583 out. Rerunning `slate` queued nothing.

## DQ demonstration, agent step
`--series standouts --max-quarantine-pct 0`: outcome `skipped_data_quality`, rule `quarantine_share_over_limit`,
"0.145% of games are quarantined, limit 0.0%", no post, no Claude call. The override can only tighten the limit. No data was altered.

## Airflow `cbb_weekly_agent`
Cron `0 2 * * 1,2,3,4,6` UTC, two hours after `cbb_daily`: upcoming Mon, movers Tue, standouts Wed, leaders Thu, slate Sat
(Friday evening Pacific). `airflow dags test ... -c '{"all_series": true}'` in a throwaway home: 5 agent tasks and
`record_run` succeeded; every series returned `duplicate_not_queued`. In the running instance it is listed and **paused**.

## Claude Desktop
README section added. Verified with a client that starts the server as Desktop would (bare environment, cwd `/`): four
tools listed, `gate_status` and `get_candidates` answered, `fct_game` refused. **Not tried in the Claude Desktop app.**

## Guards watched failing (all restored)
| Break | Red |
|---|---|
| R-039 formula back | `matchup_score_gives_a_game_with_no_line_the_median_closeness` |
| Points floor removed | `standout_needs_the_points_the_z_score_the_minutes_and_the_earlier_games` |
| Cap removed | `standout_keeps_only_the_highest_z_players_up_to_the_cap` |
| Allowlist removed | `test_any_other_table_is_refused` |
| Unfootnoted-number check removed | `test_validator_rejects_a_number_with_no_footnote` |
| Footnote value check removed | `test_validator_rejects_a_footnote_that_does_not_match_the_mart` |
| A fifth tool | `test_tool_list_is_exactly_these_four` |
| Gate not re-checked in `queue_post` | `test_a_blocked_gate_logs_the_skip_and_never_calls_claude` (green at first: the test sent an invalid post; fixed, then red) |
| Text added to the hash | `test_a_second_post_for_the_same_series_and_week_is_not_queued` |
| Channel strip removed | `test_a_channel_name_from_the_row_is_not_a_number_to_footnote` |
| Neutral-site rule removed | `test_validator_rejects_at_for_a_neutral_site_game` |

## Counts
`dbt source freshness` clean; `dbt build` PASS=42; `dbt test` PASS=72 WARN=4 ERROR=0 (the 4 known); `pytest -q` 128 passed.

## Findings, and what is not verified
1. **This week is used up.** Today's live runs hold the ISO week 51 slot for all five series, so scheduled runs would queue
   nothing until Monday Dec. 21, including Saturday's slate with its lines. Deleting a queue row frees its slot.
2. **A rejected post still holds its slot**, so it cannot be redrafted that week. Letting `rejected` rows not count would fix it.
3. The dedupe key is series, platform and ISO week, not the post text: a redraft differs in wording, so a text hash would not dedupe.
4. **The validator checks numbers, not attribution.** A correct number given to the wrong team, or an unsupported
   non-numeric claim, would pass. Human review is still needed.
5. AG-06 lists four outcomes; `duplicate_not_queued`, `rejected_by_validator`, `no_candidates` and `error` were added.
6. More Claude calls than the estimate of "a few dozen": two sample sets were regenerated, one of them wasted because an
   edit script failed to apply. Token totals for discarded and fixture runs are not in the log; the 25 kept samples used
   112,194 in and 37,570 out.
7. No refusal fallback is configured (not tried through the proxy). `linkedin` is configured but was not run.
8. `airflow dags list` on the running instance shows `cbb_daily` twice; not investigated.
9. `notebooks/explore_marts.ipynb`, asked for during the round, is not part of this commit.

**Start 2026-12-14 2:17 PM / End 2:38 PM : 21:52**
