"""R-057: approved posts go to X through social_publisher (soc), at their series' time or within 10 minutes if late.

The capstone never holds an X token: soc posts to @marc4data and enforces the daily cap, the gap, the hash and the off switch.
This module decides *when* and hands soc one manifest per post. No Airflow import, so every rule here is tested in `.venv-dev`.
Every hand-over is a dry run while `publish.live` is false.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from cbb import queries

REPO = Path(__file__).resolve().parents[2]
PACIFIC = ZoneInfo("America/Los_Angeles")
EXIT_OUTCOME_UNKNOWN = 3


def sha256_text(text: str) -> str:
    """The hash soc checks: SHA-256 of the exact UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def publish_at(series: str, cfg: dict, period: str, posted_utc: datetime) -> datetime:
    """When the series' post goes out (naive UTC): `at` Pacific, `days_after_period` after the period's date; `asap` is the posting time.

    A post queued after that time is simply due as soon as it is approved (due_at takes the later of the two).
    """
    rule = cfg["agent"]["series"][series]["publish"]
    if rule.get("asap"):
        return posted_utc
    day = date.fromisoformat(period.split(":", 1)[1][:10]) + timedelta(days=rule["days_after_period"])
    hour, minute = (int(x) for x in rule["at"].split(":"))
    local = datetime.combine(day, time(hour, minute), tzinfo=PACIFIC)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def due_at(scheduled_utc: datetime, approved_utc: datetime) -> datetime:
    """Due is the later of the series' publish time and the approval: an old post approved today goes out now, not never."""
    return max(scheduled_utc, approved_utc)


def manifest(row: dict, cfg: dict) -> dict:
    """The JSON handed to `publish-external`: text, its hash, absolute image paths, and dry_run from the switch. No secret."""
    images = row.get("images") or []
    if isinstance(images, str):
        images = json.loads(images)
    paths = [str(p if Path(p).is_absolute() else REPO / p) for p in (i["path"] for i in images)]
    approved = row["approved_at_utc"]
    return {"source": "cbb", "source_post_id": row["post_id"], "platform": "x", "text": row["post_text"],
            "approved_text_sha256": row["approved_text_sha256"],
            "approved_at_utc": (approved if isinstance(approved, str) else approved.strftime("%Y-%m-%dT%H:%M:%SZ")),
            "approved_by": cfg["publish"]["approved_by"], "images": paths, "allow_link": False,
            "dry_run": not cfg["publish"]["live"]}


def call_soc(man: dict, cfg: dict, runner=subprocess.run) -> tuple[int, dict]:
    """Run soc's `publish-external` in its own environment (its .env and journal). Returns (exit code, the one JSON line).

    An answer that cannot be read after a live request is outcome_unknown, never failed: the post may be live.
    """
    p = cfg["publish"]
    cmd = [p["uv"], "run", "--directory", p["soc_repo"], "publish-external"]      # no argument: soc reads the manifest from stdin ("-" is a file name)
    live = not man["dry_run"]
    unknown = {"status": "outcome_unknown" if live else "failed", "platform_post_id": None, "url": None, "cost_usd": 0.0}
    try:
        done = runner(cmd, input=json.dumps(man), capture_output=True, text=True, timeout=p["timeout_s"])
    except subprocess.TimeoutExpired:
        return EXIT_OUTCOME_UNKNOWN if live else 1, {**unknown, "reason": f"no answer from publish-external in {p['timeout_s']} s"}
    except OSError as err:
        return 1, {**unknown, "status": "failed", "reason": f"publish-external could not start: {err}"}
    lines = [ln for ln in (done.stdout or "").splitlines() if ln.strip()]
    try:
        out = json.loads(lines[-1])
    except (IndexError, ValueError):
        return (EXIT_OUTCOME_UNKNOWN if live else 1), {**unknown, "reason": f"publish-external gave no JSON (exit {done.returncode}): {(done.stderr or '')[-200:]}"}
    return done.returncode, out


def classify(out: dict, cfg: dict) -> str:
    """The row's publish_status: soc's status, except that a refusal for the switch, the cap or the gap is `waiting`, not an error."""
    status = out.get("status")
    if status == "refused" and any(w in (out.get("reason") or "") for w in cfg["publish"]["waiting_reasons"]):
        return "waiting"
    return status if status in ("published", "dry_run", "refused", "failed", "outcome_unknown") else "failed"


def _row(cur, cols=("post_id", "series", "post_text", "approved_text_sha256", "approved_at_utc", "images")) -> list[dict]:
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def run_once(cur, db: str, ops: str, cfg: dict, now: datetime, runner=subprocess.run, alert=lambda text: None) -> dict:
    """One pass: hand every due, approved, unpublished post to soc, oldest first. Returns a small JSON summary."""
    live = bool(cfg["publish"]["live"])
    cur.execute(queries.due_posts(db, ops), (1 if live else 0, now))
    due = _row(cur)
    summary = {"live": live, "due": len(due), "results": {}}
    for row in due:
        man = manifest(row, cfg)
        code, out = call_soc(man, cfg, runner)
        status = classify(out, cfg)
        published_at = now if status == "published" else None
        cur.execute(queries.set_publish_result(db, ops), (status, out.get("platform_post_id"), out.get("url"), published_at,
                                                          out.get("reason") if status != "published" else None, json.dumps(man), row["post_id"]))
        if status != "waiting":                                          # a waiting post is tried again in ten minutes: not an event
            outcome = {"published": "published_to_x", "dry_run": "published_to_sandbox"}.get(status, status)
            cur.execute(queries.insert_action(db, ops),
                        (f"publish-{row['post_id']}", now, row["series"], json.dumps({"dag": "cbb_publish", "live": live}),
                         json.dumps({"post_id": row["post_id"], "status": status, "reason": out.get("reason"), "url": out.get("url")}),
                         "publish", outcome, "", "", 0, 0))
        summary["results"][row["post_id"]] = {"status": status, "reason": out.get("reason"), "url": out.get("url")}
        if status == "outcome_unknown":
            alert(f":warning: cbb_publish: post {row['post_id']} ({row['series']}) got no answer from X after the request. It may be live. "
                  f"It will not be sent again. Look at x.com/marc4data; if it is not there, Marc clears it in soc "
                  f"(`uv run publish-external --clear-unknown cbb:{row['post_id']}`).")
        if status == "waiting":                                          # the switch, the cap or the gap stops every post, not only this one
            break
    return summary
