"""Run dbt from cbb_daily (OP-10, OP-20, OP-22). dbt lives in .venv-dev, Airflow in .venv, so dbt runs as a subprocess.

Three steps, in this order, each a task: source freshness (DQ-07), `dbt build` for models, snapshots and unit tests, then
`dbt test` for the data tests. Tests run last on purpose: dbt skips everything downstream of a model whose test fails, and
the validated mart must still be built (without the quarantined games) when a rule flags a game.
Every step carries the run tag as the Snowflake query_tag, like every other connection in the project.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from cbb.airflow_common import run_tag

REPO = Path(__file__).resolve().parents[2]
PROJECT_DIR = REPO / "dbt"

STEPS = {
    "freshness": ["source", "freshness"],
    "build": ["build", "--exclude-resource-type", "test"],
    "test": ["test", "--exclude-resource-type", "unit_test"],
    # R-055: the Monday rankings reload rebuilds and tests only what reads the rankings (the poll calendar, movers, and the
    # ranks the upcoming, slate and digest marts show)
    "rankings_build": ["build", "--exclude-resource-type", "test", "--select", "stg_cbbd__rankings+"],
    "rankings_test": ["test", "--exclude-resource-type", "unit_test", "--select", "stg_cbbd__rankings+"],
}


class DbtFailed(RuntimeError):
    """A dbt step returned an error. The message carries the summary, not credentials."""

    def __init__(self, message: str, failed: list[dict] | None = None):
        super().__init__(message)
        self.failed = failed or []


class DbtTestsFailed(DbtFailed):
    """A test found bad rows, or too many games were quarantined. Same data, same result: a retry cannot help."""


def dbt_bin() -> str:
    return os.environ.get("DBT_BIN") or str(REPO / ".venv-dev" / "bin" / "dbt")


def command(step: str, project_dir: Path = PROJECT_DIR) -> list[str]:
    return [dbt_bin(), *STEPS[step], "--project-dir", str(project_dir), "--profiles-dir", str(project_dir)]


def step_env(tag: str, environ: dict | None = None) -> dict:
    """The environment for a dbt step: the caller's plus the run tag (OP-20). No Snowflake password exists to pass."""
    env = dict(os.environ if environ is None else environ)
    env["DBT_QUERY_TAG"] = tag
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def summarize(results: list[dict]) -> dict:
    """Counts by resource type and status, plus the names of warned and failed tests with their failing-row counts."""
    out: dict = {"counts": {}, "warned": [], "failed": []}
    for r in results:
        kind = r["unique_id"].split(".")[0]
        status = r["status"]
        out["counts"].setdefault(kind, {}).setdefault(status, 0)
        out["counts"][kind][status] += 1
        name = r["unique_id"].split(".")[2] if r["unique_id"].count(".") >= 2 else r["unique_id"]
        if status == "warn":
            out["warned"].append({"test": name, "rows": r.get("failures")})
        elif status in ("fail", "error", "runtime error"):
            out["failed"].append({"node": name, "status": status, "rows": r.get("failures"), "message": (r.get("message") or "")[:200]})
    return out


def read_results(step: str, project_dir: Path = PROJECT_DIR) -> list[dict]:
    path = project_dir / "target" / ("sources.json" if step == "freshness" else "run_results.json")
    data = json.loads(path.read_text())
    if step == "freshness":
        return [{"unique_id": r["unique_id"], "status": r["status"]} for r in data["results"]]
    return data["results"]


def run_step(step: str, *, dag: str, task: str, ds: str, run: str, project_dir: Path = PROJECT_DIR,
             runner=subprocess.run, timeout_s: int = 900, environ: dict | None = None) -> dict:
    """Run one dbt step with the run tag; return a small summary. Raise DbtFailed if dbt reports an error."""
    tag = run_tag(dag, task, ds, run)
    done = runner(command(step, project_dir), env=step_env(tag, environ), cwd=str(project_dir), capture_output=True, text=True, timeout=timeout_s)
    try:
        summary = summarize(read_results(step, project_dir))
    except (OSError, ValueError, KeyError):
        summary = {"counts": {}, "warned": [], "failed": []}
    summary["step"] = step
    summary["returncode"] = done.returncode
    if done.returncode != 0:
        tail = (done.stdout or "")[-1500:] + (done.stderr or "")[-500:]
        message = f"dbt {step} failed (exit {done.returncode}), {len(summary['failed'])} failed node(s)\nfailed={summary['failed']}\n{tail}"
        if any(f["status"] == "fail" for f in summary["failed"]):
            raise DbtTestsFailed(message, summary["failed"])
        raise DbtFailed(message, summary["failed"])
    return summary


def quarantine_summary(execute, database: str, marts: str, quarantine: str) -> dict:
    """Quarantined games by rule, and their share of all games. `execute(sql)` returns rows; identifiers come from .env."""
    for ident in (database, marts, quarantine):
        if not ident.replace("_", "").isalnum():
            raise ValueError(f"unsafe identifier {ident!r}")
    by_rule = execute(f"select rule_failed, count(distinct game_id) from {database}.{quarantine}.quarantine_games group by 1 order by 1")
    games, quarantined = execute(
        f"select (select count(*) from {database}.{marts}.fct_game), (select count(distinct game_id) from {database}.{quarantine}.quarantine_games)")[0]
    return {"quarantined_games": int(quarantined), "games": int(games), "by_rule": {r: int(n) for r, n in by_rule},
            "share_pct": round(100.0 * quarantined / games, 3) if games else 0.0}


def check_quarantine_share(summary: dict, max_pct: float) -> None:
    """A bad load that quarantines a large part of the games must not pass quietly."""
    if summary["share_pct"] > max_pct:
        failed = [{"node": rule, "status": "quarantined", "rows": games, "message": "games held out of the validated marts"}
                  for rule, games in summary["by_rule"].items()]
        raise DbtTestsFailed(f"{summary['quarantined_games']} of {summary['games']} games are quarantined "
                             f"({summary['share_pct']}%), above the allowed {max_pct}%", failed)
