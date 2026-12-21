"""Run one series from Airflow: the agent needs the MCP and Anthropic SDKs, which live in .venv-dev, so it is a subprocess."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def agent_python() -> str:
    return os.environ.get("AGENT_PYTHON") or str(REPO / ".venv-dev" / "bin" / "python")


def run(series: str, *, dag: str, task: str, ds: str, run: str, timeout_s: int = 600, runner=subprocess.run, scheduled_for: str = "") -> dict:
    """Return a small summary of the agent run. A failed process or an `error` outcome fails the task."""
    cmd = [agent_python(), "-m", "cbb.agent.run", "--series", series, "--dag", dag, "--task", task, "--ds", ds, "--run", run]
    if scheduled_for:
        cmd += ["--scheduled-for", scheduled_for]
    env = {**os.environ, "PYTHONPATH": str(REPO / "include"), "PYTHONDONTWRITEBYTECODE": "1"}
    done = runner(cmd, env=env, cwd=str(REPO), capture_output=True, text=True, timeout=timeout_s)
    if done.returncode != 0:
        raise RuntimeError(f"agent {series} failed (exit {done.returncode}):\n{(done.stderr or '')[-1500:]}")
    out = json.loads(done.stdout.strip().splitlines()[-1])
    if out["outcome"] == "error":
        raise RuntimeError(f"agent {series}: {out['decision'].get('reason')}")
    return {k: out.get(k) for k in ("series", "outcome", "tokens_in", "tokens_out", "post_len")} | {"decision": out["decision"].get("rule")}
