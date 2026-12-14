"""The four tools' behaviour, independent of the transport."""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone

from cbb.mcp import data
from cbb.mcp.validator import validate_post

OUTCOMES = ("queued", "skipped_data_quality", "approved", "published_to_sandbox",
            "duplicate_not_queued", "rejected_by_validator", "no_candidates", "error")


def _utc(text: str) -> datetime:
    t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return t.astimezone(timezone.utc).replace(tzinfo=None) if t.tzinfo else t


class Tools:
    def __init__(self, store, cfg: dict, run_id: str, max_quarantine_pct: float | None = None):
        """`max_quarantine_pct` can only tighten the configured limit: it is how the gate is demonstrated (section 6)."""
        self.store, self.cfg, self.run_id = store, cfg, run_id
        limit = cfg["dq"]["max_quarantined_share_pct"]
        self.max_quarantine_pct = limit if max_quarantine_pct is None else min(limit, max_quarantine_pct)

    def gate_status(self, series: str) -> dict:
        mart, gate, now = data.mart_for(series), self.cfg["agent"]["gate"], self.store.now()
        run, built = self.store.latest_run(), self.store.mart_built_at(mart)
        age = lambda t: round((now - t).total_seconds() / 3600, 1)
        out = {"series": series, "mart": mart, "status": "ok", "rule": None, "detail": None,
               "daily_run_ds": run and run["ds"], "daily_run_age_h": run and age(run["recorded_at_utc"]),
               "quarantine_share_pct": run and run["quarantine_share_pct"], "max_quarantine_share_pct": self.max_quarantine_pct,
               "mart_age_h": built and age(built)}
        blocked = None
        if run is None:
            blocked = ("daily_run_missing", "no cbb_daily run is recorded")
        elif out["daily_run_age_h"] > gate["max_run_age_hours"]:
            blocked = ("daily_run_stale", f"the last cbb_daily run is {out['daily_run_age_h']} h old")
        elif run["quarantine_share_pct"] is None:
            blocked = ("quarantine_share_unknown", "the last run recorded no quarantine share")
        elif run["quarantine_share_pct"] > self.max_quarantine_pct:
            blocked = ("quarantine_share_over_limit",
                       f"{run['quarantine_share_pct']}% of games are quarantined, limit {self.max_quarantine_pct}%")
        elif built is None or out["mart_age_h"] > gate["max_mart_age_hours"]:
            blocked = ("mart_stale", f"{mart} was last built {out['mart_age_h']} h ago")
        if blocked:
            out.update(status="blocked", rule=blocked[0], detail=blocked[1])
        return out

    def get_candidates(self, series: str, limit: int = 10) -> dict:
        mart = data.mart_for(series)
        limit = max(1, min(int(limit), 25))
        return {"series": series, "mart": mart,
                "candidates": data.candidates(mart, self.store.rows(mart), limit, self.store.now())}

    def queue_post(self, series: str, platform: str, text: str, footnotes: list[dict], scheduled_for_utc: str) -> dict:
        mart = data.mart_for(series)
        limits = self.cfg["agent"]["platform_limits"]
        if platform not in limits:
            return {"status": "rejected", "reasons": [f"platform must be one of {sorted(limits)}"]}
        gate = self.gate_status(series)                                 # AG-03: a blocked series writes no post
        if gate["status"] == "blocked":
            return {"status": "rejected", "reasons": [f"the gate is blocked: {gate['rule']}"]}
        rows = {r["id"]: r for r in self.store.rows(mart)}
        reasons = validate_post(text, footnotes, rows, limits[platform])
        if reasons:
            return {"status": "rejected", "reasons": reasons}
        when = _utc(scheduled_for_utc)
        year, week, _ = when.isocalendar()
        content_hash = hashlib.sha256(f"{series}|{platform}|{year}-W{week:02d}".encode()).hexdigest()
        sources = [{"id": f["id"], "game_id": rows[f["id"]].get("game_id"), "player_id": rows[f["id"]].get("athlete_id"),
                    "stat": f["stat"], "value": rows[f["id"]][f["stat"]]} for f in footnotes]
        post = {"post_id": str(uuid.uuid4()), "run_id": self.run_id, "series": series, "platform": platform, "post_text": text,
                "post_len": len(text), "scheduled_for_utc": when, "embargo_until_utc": when, "review_status": "ready_for_review",
                "content_hash": content_hash, "source_rows": sources}
        if not self.store.insert_post(post):
            return {"status": "duplicate", "post_id": None, "content_hash": content_hash,
                    "reasons": [f"{series} already has a {platform} post for ISO week {year}-W{week:02d}"]}
        return {"status": "queued", "post_id": post["post_id"], "content_hash": content_hash, "post_len": len(text),
                "review_status": post["review_status"], "dry_run": self.store.dry_run}

    def log_action(self, series: str, outcome: str, action: str, decision: dict, evidence: dict, model: str = "",
                   prompt_version: str = "", tokens_in: int = 0, tokens_out: int = 0) -> dict:
        data.mart_for(series)
        if outcome not in OUTCOMES:
            raise ValueError(f"outcome must be one of {OUTCOMES}")
        self.store.insert_action({"run_id": self.run_id, "run_time_utc": datetime.now(timezone.utc).replace(tzinfo=None),
                                  "series": series, "evidence": evidence, "decision": decision, "action": action,
                                  "outcome": outcome, "model": model, "prompt_version": prompt_version,
                                  "tokens_in": tokens_in, "tokens_out": tokens_out})
        return {"logged": True, "outcome": outcome, "dry_run": self.store.dry_run}
