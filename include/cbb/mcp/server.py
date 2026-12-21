"""MCP server over stdio: `python -m cbb.mcp.server`. Four tools, no SQL, no table names.

The caller describes itself with CBB_DAG, CBB_TASK, CBB_DS and CBB_RUN (the Snowflake query tag, OP-20); by hand the dag is
`manual`. CBB_AGENT_FIXTURES=<folder> serves the frozen fixtures and writes nothing.
"""
from __future__ import annotations

import os
import uuid
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer

from cbb.config import load_config
from cbb.mcp import data
from cbb.mcp.service import Tools

load_dotenv(Path(__file__).resolve().parents[3] / ".env")       # for clients that start the server with a bare environment

server = MCPServer("cbb-agent-tools", instructions=(
    "NCAA men's basketball content tools. Series: upcoming, slate, leaders, standouts, movers, digest, saturday_live. Read candidates with "
    "get_candidates; a post is queued for human review only, and every number in it needs a footnote."))
_tools: Tools | None = None


def tools() -> Tools:
    global _tools
    if _tools is None:
        run = os.environ.get("CBB_RUN") or f"manual-{uuid.uuid4()}"
        tag = {"dag": os.environ.get("CBB_DAG", "manual"), "task": os.environ.get("CBB_TASK", "mcp_server"),
               "ds": os.environ.get("CBB_DS", date.today().isoformat()), "run": run}
        fixtures = os.environ.get("CBB_AGENT_FIXTURES")
        store = data.FixtureStore(fixtures) if fixtures else data.SnowflakeStore(tag)
        override = os.environ.get("CBB_AGENT_MAX_QUARANTINE_PCT")
        images = os.environ.get("CBB_AGENT_IMAGE_DIR")
        _tools = Tools(store, load_config(), run, float(override) if override else None, Path(images) if images else None,
                       os.environ.get("CBB_PERIOD", ""))
    return _tools


@server.tool()
def gate_status(series: str) -> dict:
    """Is the data behind this series usable? Latest daily run, quarantine share and mart freshness; 'blocked' names the rule."""
    return tools().gate_status(series)


@server.tool()
def get_candidates(series: str, limit: int = 10) -> dict:
    """Finalists from the series' validated content mart, with the ids and numbers a post may cite."""
    return tools().get_candidates(series, limit)


@server.tool()
def queue_post(series: str, platform: str, text: str, footnotes: list[dict], scheduled_for_utc: str) -> dict:
    """Queue a post for human review. footnotes: [{id, stat, value}], one for every number in text. Rejected with reasons if not."""
    return tools().queue_post(series, platform, text, footnotes, scheduled_for_utc)


@server.tool()
def log_action(series: str, outcome: str, action: str, decision: dict, evidence: dict, model: str = "",
               prompt_version: str = "", tokens_in: int = 0, tokens_out: int = 0) -> dict:
    """Write one row to the agent action log (every run, skipped ones included)."""
    return tools().log_action(series, outcome, action, decision, evidence, model, prompt_version, tokens_in, tokens_out)


if __name__ == "__main__":
    server.run("stdio")
