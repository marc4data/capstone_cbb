"""One agent run for one series: gate, candidates, draft, queue, log. `python -m cbb.agent.run --series upcoming`."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from mcp import Client, StdioServerParameters

from cbb.agent.draft import Drafter, NoDraft, request_text, system_prompt
from cbb.config import load_config

INCLUDE = Path(__file__).resolve().parents[2]


class ToolFailed(RuntimeError):
    pass


async def call(client, name: str, **arguments) -> dict:
    result = await client.call_tool(name, arguments)
    text = result.content[0].text if result.content else "{}"
    if result.is_error:
        raise ToolFailed(f"{name}: {text[:500]}")
    value = result.structured_content if isinstance(result.structured_content, dict) else json.loads(text)
    return value["result"] if set(value) == {"result"} else value


def server_params(env: dict) -> StdioServerParameters:
    child = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")}      # the server never calls Claude
    child.update(env, PYTHONPATH=str(INCLUDE), PYTHONDONTWRITEBYTECODE="1")
    return StdioServerParameters(command=sys.executable, args=["-m", "cbb.mcp.server"], env=child)


async def run_series(client, drafter_for, series: str, cfg: dict, scheduled_for_utc: str, note: str = "") -> dict:
    """The five steps. `drafter_for(system)` builds the Claude side, so tests can stand in for it."""
    a = cfg["agent"]
    model, version, platform = a["model"], a["prompt_version"], a["platform"]
    base = {"series": series, "model": model, "prompt_version": version}

    async def log(outcome, action, decision, evidence, drafter=None):
        await call(client, "log_action", **base, outcome=outcome, action=action, decision=decision, evidence=evidence,
                   tokens_in=drafter.tokens_in if drafter else 0, tokens_out=drafter.tokens_out if drafter else 0)
        return {**base, "outcome": outcome, "action": action, "decision": decision, "evidence": evidence,
                "tokens_in": drafter.tokens_in if drafter else 0, "tokens_out": drafter.tokens_out if drafter else 0}

    gate = await call(client, "gate_status", series=series)
    if gate["status"] == "blocked":
        return await log("skipped_data_quality", "no_post", {"rule": gate["rule"], "reason": gate["detail"]}, {"gate": gate})
    found = (await call(client, "get_candidates", series=series, limit=a["candidates_limit"]))["candidates"]
    if not found:
        return await log("no_candidates", "no_post", {"reason": "the mart has no finalists"}, {"gate": gate})
    drafter = drafter_for(system_prompt(version))
    evidence = {"gate": gate, "candidate_ids": [c["id"] for c in found], "rejections": []}
    reasons: list[str] = []
    try:
        for attempt in range(1 + a["max_redrafts"]):
            draft = (drafter.first(request_text(version, series, platform, a["platform_limits"][platform], found, note))
                     if attempt == 0 else drafter.redraft(reasons))
            result = await call(client, "queue_post", series=series, platform=platform, text=draft["post_text"],
                                footnotes=draft["footnotes"], scheduled_for_utc=scheduled_for_utc)
            decision = {"stories": draft["stories"], "attempts": attempt + 1}
            if result.get("images"):
                decision["images"] = result["images"]
            evidence.update(post_text=draft["post_text"], footnotes=draft["footnotes"])
            if result["status"] == "queued":
                return {**await log("queued", "queue_post", {**decision, "post_id": result["post_id"]}, evidence, drafter),
                        "post_len": result["post_len"]}
            if result["status"] == "duplicate":
                return await log("duplicate_not_queued", "queue_post", {**decision, "reason": result["reasons"][0]}, evidence, drafter)
            reasons = result["reasons"]
            evidence["rejections"].append({"post_text": draft["post_text"], "reasons": reasons})
    except NoDraft as err:
        return await log("error", "no_post", {"reason": str(err)}, evidence, drafter)
    return await log("rejected_by_validator", "no_post", {"reasons": reasons}, evidence, drafter)


def claude_drafter(cfg: dict, run_id: str):
    import anthropic
    client = anthropic.Anthropic(default_headers={"x-session-id": run_id}, timeout=120)   # the class proxy requires a session id
    return lambda system: Drafter(client, cfg["agent"]["model"], system, cfg["agent"]["max_tokens"])


async def main_async(args) -> dict:
    cfg = load_config()
    run_id = args.run or f"manual-{uuid.uuid4()}"
    env = {"CBB_DAG": args.dag, "CBB_TASK": args.task or f"agent_{args.series}", "CBB_DS": args.ds, "CBB_RUN": run_id}
    if args.fixtures:
        env["CBB_AGENT_FIXTURES"] = str(Path(args.fixtures).resolve())
    if args.period:
        env["CBB_PERIOD"] = args.period
    if args.max_quarantine_pct is not None:
        env["CBB_AGENT_MAX_QUARANTINE_PCT"] = str(args.max_quarantine_pct)
    scheduled = args.scheduled_for or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    async with Client(server_params(env)) as client:
        out = await run_series(client, claude_drafter(cfg, run_id), args.series, cfg, scheduled)
    return {**out, "run_id": run_id}


def render_only(args) -> dict:
    """Draw a series' graphic from the live marts (or the fixtures) without drafting or queueing anything."""
    from cbb.mcp import data
    from cbb.mcp.service import REPO, Tools
    tag = {"dag": args.dag, "task": f"render_{args.series}", "ds": args.ds, "run": args.run or f"manual-{uuid.uuid4()}"}
    store = data.FixtureStore(args.fixtures) if args.fixtures else data.SnowflakeStore(tag)
    images = Tools(store, load_config(), tag["run"]).draw(args.series, [])
    folder = REPO / "data" / "previews"
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, image in enumerate(images):
        path = folder / f"{args.series}{'' if i == 0 else f'-{i + 1}'}.png"
        path.write_bytes(image.png)
        paths.append(str(path.relative_to(REPO)))
    return {"series": args.series, "images": paths}


def main(argv=None) -> None:
    load_dotenv(INCLUDE.parent / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", required=True)
    ap.add_argument("--render-only", action="store_true", help="draw the graphic only: no Claude call, nothing queued")
    ap.add_argument("--dag", default="manual")
    ap.add_argument("--task", default="")
    ap.add_argument("--ds", default=date.today().isoformat())
    ap.add_argument("--run", default="")
    ap.add_argument("--scheduled-for", default="")
    ap.add_argument("--period", default="", help="the period the post covers, for a post made by hand: an ISO date (the Saturday a game "
                                                  "week ends with, the Friday, the day, a day in the poll week) or DATE-HH for saturday_live")
    ap.add_argument("--fixtures", help="dry run on this fixture folder: nothing is written")
    ap.add_argument("--max-quarantine-pct", type=float, help="tighten the gate, to demonstrate a blocked series")
    args = ap.parse_args(argv)
    out = render_only(args) if args.render_only else asyncio.run(main_async(args))
    print(json.dumps(out, default=str))


if __name__ == "__main__":
    main()
