"""AG-07. `python -m cbb.agent.fixtures freeze` copies the five real marts into agent/fixtures/;
`python -m cbb.agent.fixtures samples` runs the agent on them (dry run, nothing written) five times per series."""
from __future__ import annotations

import asyncio
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv
from mcp import Client

from cbb.agent import run
from cbb.config import load_config
from cbb.mcp import data

REPO = Path(__file__).resolve().parents[3]
FOLDER = REPO / "agent" / "fixtures"
SAMPLES = 5
LABEL = "FIXTURE (NFR-03): real rows frozen from the content marts, for tests and dry runs. Not current data."


def freeze(only: list[str] | None = None) -> None:
    """Freeze every content mart, or only the named ones (R-052: a new mart is added without re-freezing the others)."""
    tag = {"dag": "manual", "task": "agent_freeze_fixtures", "ds": date.today().isoformat(), "run": "manual"}
    store = data.SnowflakeStore(tag)
    FOLDER.mkdir(parents=True, exist_ok=True)
    now, last = store.now(), store.latest_run()
    marts = [m for m in [*data.SERIES.values(), *data.EXTRA.values()] if m not in data.OPS_TABLES and (not only or m in only)]
    for mart in marts:
        rows = sorted(store.rows(mart), key=lambda r: r["id"])
        (FOLDER / f"{mart}.json").write_text(
            '{"fixture": "%s", "mart": "%s", "rows": [\n' % (LABEL, mart) + ",\n".join(json.dumps(r) for r in rows) + "\n]}\n")
        print(mart, len(rows))
    built = {m: store.mart_built_at(m).isoformat(timespec="seconds") for m in marts if m in data.SERIES.values()}
    if only:                                       # keep the existing freeze time and gate; add the new marts' build times
        meta = json.loads((FOLDER / "gate.json").read_text())
        meta["mart_built_at_utc"].update(built)
    else:
        meta = {"fixture": LABEL, "frozen_at_utc": now.isoformat(timespec="seconds"),
                "latest_run": {**last, "recorded_at_utc": last["recorded_at_utc"].isoformat(timespec="seconds")},
                "mart_built_at_utc": built}
    (FOLDER / "gate.json").write_text(json.dumps(meta, indent=1) + "\n")


async def series_samples(series: str, cfg: dict, frozen_at: str) -> list[dict]:
    out: list[dict] = []
    env = {"CBB_AGENT_FIXTURES": str(FOLDER), "CBB_RUN": f"fixture-{series}", "CBB_DAG": "manual", "CBB_TASK": "agent_samples",
           "CBB_AGENT_IMAGE_DIR": str(FOLDER / "samples")}
    async with Client(run.server_params(env)) as client:
        for k in range(1, SAMPLES + 1):
            used = "; ".join(s["why_ids"] for s in out)
            note = (f"This is sample {k} of {SAMPLES}. Take a different angle and, where the finalists allow, different rows "
                    f"from these already used: {used}.\n" if out else "")
            r = await run.run_series(client, run.claude_drafter(cfg, f"fixture-{series}-{k}"), series, cfg, frozen_at + "Z", note)
            images = r["decision"].get("images", [])
            for n, image in enumerate(images, 1):                       # stable names: <series>-<sample>[-<image>].png
                name = f"{series}-{k}{'' if n == 1 else f'-{n}'}.png"
                (REPO / image["path"]).replace(FOLDER / "samples" / name)
                image["path"] = f"agent/fixtures/samples/{name}"
            out.append({**r, "why_ids": ", ".join(s["id"] for s in r["decision"].get("stories", []))})
            print(series, k, r["outcome"], r["tokens_in"], r["tokens_out"], flush=True)
    return out


def write_samples(series: str, results: list[dict]) -> None:
    folder = FOLDER / "samples"
    folder.mkdir(exist_ok=True)
    lines = [f"# {series}: {SAMPLES} sample posts (FIXTURE, dry run, nothing queued)", ""]
    for k, r in enumerate(results, 1):
        ev = r["evidence"]
        lines += [f"## Sample {k}: {r['outcome']}, {len(ev.get('post_text', ''))} characters, "
                  f"attempts {r['decision'].get('attempts', '-')}", "", "```", ev.get("post_text", "(none)"), "```", "", "Why these:"]
        lines += [f"- `{s['id']}`: {s['why']}" for s in r["decision"].get("stories", [])]
        lines += [""] + [f"![{series} sample {k}]({Path(i['path']).name})" for i in r["decision"].get("images", [])]
        lines += ["", "Footnotes: " + "; ".join(f"`{f['id']}.{f['stat']}` = {f['value']}" for f in ev.get("footnotes", [])), ""]
        for rej in ev.get("rejections", []):
            lines += ["Rejected draft: " + rej["post_text"].replace("\n", " / "), *[f"- {x}" for x in rej["reasons"]], ""]
    (folder / f"{series}.md").write_text("\n".join(lines) + "\n")
    (folder / f"{series}.json").write_text(json.dumps([{k: v for k, v in r.items() if k != "why_ids"} for r in results], indent=1) + "\n")


async def samples(which: list[str]) -> None:
    cfg = load_config()
    frozen_at = json.loads((FOLDER / "gate.json").read_text())["frozen_at_utc"]
    results = await asyncio.gather(*(series_samples(s, cfg, frozen_at) for s in which))
    for s, r in zip(which, results):
        write_samples(s, r)


if __name__ == "__main__":
    load_dotenv(REPO / ".env")
    if sys.argv[1] == "freeze":
        freeze(sys.argv[2:])
    else:
        asyncio.run(samples(sys.argv[2:] or [s for s, m in data.SERIES.items() if m not in data.OPS_TABLES]))
