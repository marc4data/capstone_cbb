# cbb-main-R-044 report: a data-built graphic per post, prompt v2, rejected posts free their slot

Requests R-044, R-046, R-048. Requirements AG-02 to AG-09. Run 2026-12-14, by hand. CBBD API calls: 0.
`cbb_weekly_agent` stays paused. `cbb_daily` was not paused; all checks finished before 4 PM Pacific.

## The five old rows, and the slot
All five R-010 rows are `rejected` (`scripts/review_post.py`, one `human_review` action each, dag `manual`), with your
reasons: slate "'at' for neutral-site games", movers "describes the 12-07 poll", the other three "superseded by v2".
The insert is now "unless a row that is not rejected has this hash". Verified live: each series has one rejected and one
`ready_for_review` row with the **same** `content_hash`.

## Marts
| Mart | Change | Rows |
|---|---|---|
| `mart_ranking_mover_results` | new: each big mover's games between the two polls, opponent's rank then, site, score, W/L | 38 |
| `mart_standout_game_logs` | new: each standout player's season, with the mean and SD before each game | 110 |
| `mart_stat_leaders` | added MPG, PPG, RPG, APG, threes made, FG%, TS% | 50 |
| `mart_weekend_slate` | now the best 20 per game day | 60 |
| `mart_upcoming_games` | added `score_rank`; the graphic shows the top 10 | 297 |

## One live graphic per series (today's data, queued)
| Series | Graphic | Post |
|---|---|---|
| slate | [Sun](../../data/posts/d655a3f2-14fc-4da5-b282-8f37113633c2.png), [day 2](../../data/posts/d655a3f2-14fc-4da5-b282-8f37113633c2-2.png), [day 3](../../data/posts/d655a3f2-14fc-4da5-b282-8f37113633c2-3.png) | "Dec. 20 is the day to plan around. 3 p.m. ET on ESPN: No. 10 Virginia vs. No. 16 UConn, no line yet. 7:30 p.m. ET on ESPN2: No. 1 Illinois vs. Missouri, no line yet either. Catch the afternoon game, then come back for the top-ranked team at night." |
| upcoming | [table](../../data/posts/bb686cb9-b391-4df4-8f89-cbd06d040b1b.png) | "Circle West Virginia vs. Wake Forest on Dec. 19, 3:30 p.m. ET. No line yet, and the ratings see real daylight between them: No. 22 West Virginia sits at a 26.9 net rating, Wake Forest at 16.1. Worth watching to see whether that gap shows up on the floor." |
| leaders | [tables](../../data/posts/dc52973d-ea03-4470-a6ec-a68f7a357691.png) | "New Mexico's Jake Hall leads scoring at 27.3 a game, but UCF's Dior Johnson is at 27 in 11 games to Hall's 9. Michigan State's Jeremy Fears Jr. leads assists at 9 a game with 70.3% true shooting; TCU's Brock Harding is at 8.8 on 55.9%." |
| standouts | [game logs](../../data/posts/9ea844cf-bf63-46df-8dec-d4e97fa18853.png) | "Makhai Valentine scored 30 for George Mason on Dec. 8, after averaging 6.6 over 9 games. Keyshawn Hall hung 40 on Alabama for St. John's on Dec. 12. Duor Duor's 21 for North Carolina Central against Drake came from a 3.1 average." |
| movers | [12-14 poll](../../data/posts/09e25e9d-41f1-4a9b-98a7-5e071381e17c.png) | "LSU jumped 9 spots in the AP poll, from 14 to 5, and it played only once all week. That game: a 76-63 win over No. 1 Houston on Dec. 13, LSU vs. Houston on a neutral floor. One result, and a big move." |

`data/` is git-ignored, so those files exist only on this machine. Committed copies of each format:
[slate](../../agent/fixtures/samples/slate-1.png), [upcoming](../../agent/fixtures/samples/upcoming-1.png),
[leaders](../../agent/fixtures/samples/leaders-1.png), [standouts](../../agent/fixtures/samples/standouts-1.png),
[movers](../../agent/fixtures/samples/movers-1.png).

`--render-only` draws a series from live marts with no Claude call and nothing queued.

## Nicknames
Forbidden, not carried. The finalists hold no mascots, so the prompt says to use only the names in the rows. Carrying
`mascot` would add a column to five marts for flavour that nobody asked for.

## Sample flags: v1 against v2
| v1 flag (R-010) | v2 |
|---|---|
| Nicknames from the model ("Tigers", "Cavaliers") | none |
| "Role players", "bracket-busters" | none; the validator now rejects both |
| A leaders post without the leader | none |
| Two-game "watch list", lists read aloud | gone: the graphic carries the list |
| Same Dec. 20 games across series | the live upcoming post chose another game; dry-run samples cannot see other posts |

| v2 sample | Flag |
|---|---|
| movers 5 | "they traded places" is wrong: Utah State went 25 to 18 and BYU 19 to 24 |
| movers 4 | "very different headlines" means nothing |
| movers 2 | "Houston, ranked 1" reads stiffly |
| slate 1 | "neither team is at home" echoes the prompt |
| slate 5 | "the day's top game on our slate" rests on an internal score |
| upcoming 5 | dull ("watch to see how it plays out") |
| graphics | at phone width the slate (1800 px) needs zooming, and long names shrink; three standouts leave an empty quarter |

## Guards watched failing (all restored)
| Break | Red |
|---|---|
| Rejected rows still hold the slot | `test_a_rejected_post_frees_its_weekly_slot` |
| RPG column shows assists | `test_leaders_table_cells_equal_the_rows` |
| Mover-results window drops the previous poll's day | dbt unit test `mover_results_are_the_games_between_the_two_polls` |

`test_setup_statements_create_only_the_named_schemas_and_tables` now also allows `add column if not exists`.
`dbt build` PASS=120; `dbt test` PASS=82 WARN=4 (known) ERROR=0; `pytest -q` 136 passed.

## Tokens (`claude-sonnet-5-5`)
Live runs: 28,148 in, 7,899 out. The 25 kept samples: 180,602 in, 40,473 out. Discarded leaders and movers samples: 79,232 in, 16,010 out.

## For REQUIREMENTS.md (not edited)
- AG-05: add `images` (variant, `[{path, sha256}]`). `content_hash` is unique among rows that are not rejected, not across the table.
- AG-06: a human review logs outcome `rejected`, action `human_review`, which is not in the list.

## Findings
1. **A column name caused a false claim that passed the validator.** A v2 sample said a player "gives it away just 0.7
   times a game": `tpg` was threes made, read as turnovers. Renamed to `threes_pg`, prompt says so, leaders and movers
   regenerated (10 Claude runs beyond the one sample set planned). This is the R-046 limit in practice.
2. **This week's slots are taken again.** The DAG's runs this week will queue nothing. The slate was written Monday, with
   no lines; to get Saturday's slate with lines, reject this one before Saturday.
3. Rank columns showing decimals in the notebook were a pandas effect (blank ranks turn integers into floats). The
   Snowflake columns are `NUMBER(n,0)`. Fixed in `explore_marts.ipynb`'s `q()` helper.
4. Not tried: the v2 agent from inside Airflow (paused), and posting images to X.
5. A queued post's images are on local disk; the reviewer app (R-011) has to read the same disk.

**Start 2026-12-14 3:08 PM / End 3:29 PM : 21:08**
