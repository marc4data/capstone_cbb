# cbb-main-R-044 — Agent v2: rejected posts free their slot, the wrong slate post is rejected, prompt v2

**Session:** `main` · **Request:** R-044 (with R-046) · **Requirements:** AG-02 to AG-07
**Estimated run time:** 15–35 minutes (R-010, a larger build with LLM calls, took 22). **CBBD API calls: zero. Claude
calls:** a regenerated sample set plus one live run per series; keep it to that.
**Run after R-043**, which reschedules the agent.

Read `CLAUDE.md` first, then the R-010 report: its findings and the "Posts flagged on reading" table.

## Tasks

1. **Reject the wrong live slate post.**
   - Set the R-010 live `slate` row in `ops.post_queue` to `review_status = rejected`, with the reason: "'at' for
     neutral-site games, queued before the R-010 fix".
   - Log it in `ops.agent_action_log` as a human-review action, `dag=manual`. Marc agreed to this through Cowork.

2. **A rejected post frees its slot** (R-010 findings 1 and 2). The weekly dedupe key (series, platform, ISO week) must
   ignore `rejected` rows, so a rejected post can be redrafted the same week, while `ready_for_review` and `approved` still
   block a duplicate. Show the slate series redrafting for week 51 after task 1's rejection. Add a test, and watch it fail
   on the old key.

3. **Prompt v2** (`include/cbb/agent/prompts/v2`, with `agent.prompt_version: v2`). Fix what the sample read found:
   - Names and nicknames come only from tool data. A nickname such as "Tigers" or "Cavaliers" is not in any mart, so
     either the prompt forbids it and the validator catches it, or the marts carry a `mascot` column from `stg_cbbd__teams`
     and posts may use it. Choose, and say why.
   - No labels the data does not support, such as "role players".
   - No language that only fits another part of the season, such as "bracket-busters" in December.
   - The weekend slate lists at least 3 games, or says plainly why fewer qualify.
   - Across the five series in one week, don't lean on the same games. If two series would feature the same game, prefer
     a different one where the data allows.
   - Leader posts name the leader of each category they mention ("2-3 in true shooting" without the leader was odd).

   Keep v1 in the repo. Every queued post and log row records the prompt version it used.

4. **Regenerate the samples (AG-07) on v2** from the same frozen fixtures, 5 per series. Read them again and flag anything
   a sports fan would find wrong, odd or dull, as R-010 did. Compare with the v1 flags: what is fixed, and what is new.

5. **One live run per series on v2.** Week 51's slots are held by R-010's live rows, so these runs should mostly report
   `duplicate_not_queued`, except the slate, freed by task 1. Show the slate post and its footnotes.

6. **README** (R-046). Under design decisions, record that the validator checks numbers against the data, not who each
   number belongs to or claims without numbers. Human review of `ready_for_review` posts is the control.

7. **Green.** Run `pytest -q`, and `dbt build` and `dbt test` if any model changed. `cbb_weekly_agent` stays paused.

## Out of scope

The schedule (R-043), the reviewer app (R-011), REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-044-report.md`. Include:
- the rejected row;
- the slot test;
- the prompt v2 changes and the nickname decision;
- the v1 and v2 flags side by side;
- the new slate post;
- the Claude token totals;
- the red test names;
- findings.

The last line is the measured clock line. Commit with the ids.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-044
# R-044 — agent v2: rejected posts free their slot, wrong slate post rejected, prompt v2 from the sample read
```
