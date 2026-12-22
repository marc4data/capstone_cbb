"""The four tools' behaviour, independent of the transport."""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from cbb import publish, render, rules
from cbb.mcp import data
from cbb.mcp.validator import validate_post

REPO = Path(__file__).resolve().parents[3]
OUTCOMES = ("queued", "skipped_data_quality", "approved", "published_to_sandbox",
            "duplicate_not_queued", "rejected_by_validator", "no_candidates", "error")


def _utc(text: str) -> datetime:
    t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return t.astimezone(timezone.utc).replace(tzinfo=None) if t.tzinfo else t


class Tools:
    def __init__(self, store, cfg: dict, run_id: str, max_quarantine_pct: float | None = None, image_dir: Path | None = None,
                 period: str = ""):
        """`max_quarantine_pct` can only tighten the configured limit: it is how the gate is demonstrated (section 6).
        `period` overrides the period a post covers (R-052), for a post made by hand for an earlier game week or day."""
        self.store, self.cfg, self.run_id, self.period = store, cfg, run_id, period
        # where a queued post's graphics are written; a dry run writes them only when a folder is given
        self.image_dir = image_dir or (None if store.dry_run else REPO / "data" / "posts")
        limit = cfg["dq"]["max_quarantined_share_pct"]
        self.max_quarantine_pct = limit if max_quarantine_pct is None else min(limit, max_quarantine_pct)

    def _snapshot_gate(self, series: str, mart: str, now: datetime) -> dict:
        """R-054: the hourly Saturday post is gated on the age of its own snapshot, not on the daily run."""
        limit = self.cfg["agent"]["saturday_live"]["max_snapshot_age_min"]
        at = self.store.latest_snapshot_at()
        age = None if at is None else round((now - at).total_seconds() / 60, 1)
        out = {"series": series, "mart": mart, "status": "ok", "rule": None, "detail": None,
               "snapshot_age_min": age, "max_snapshot_age_min": limit}
        if age is None:
            out.update(status="blocked", rule="snapshot_missing", detail="no Saturday snapshot is recorded")
        elif age > limit:
            out.update(status="blocked", rule="snapshot_stale", detail=f"the newest snapshot is {age} min old, limit {limit}")
        return out

    def gate_status(self, series: str) -> dict:
        mart, gate, now = data.mart_for(series), self.cfg["agent"]["gate"], self.store.now()
        if series == "saturday_live":
            return self._snapshot_gate(series, mart, now)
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

    def _extra(self, series: str) -> list[dict]:
        mart = data.EXTRA.get(series)
        return self.store.rows(mart) if mart else []

    def period_for(self, series: str, rows: list[dict] | None = None, when: datetime | None = None) -> str:
        """The period the series' post covers: one post per series and platform per period (R-052)."""
        return rules.period_key(series, self.cfg, when or self.store.now(), rows, self.period)

    def get_candidates(self, series: str, limit: int = 10) -> dict:
        mart = data.mart_for(series)
        limit = max(1, min(int(limit), 25))
        now = self.store.now()
        all_rows = self.store.rows(mart)
        found = data.candidates(mart, all_rows, limit, now, self.period_for(series, all_rows))
        if series == "movers":                       # the results behind each move, each citable by its own id
            results = self._extra(series)
            found = [{**c, "results": [{k: v for k, v in r.items() if k not in ("mover_id", "poll_date", "team_id")}
                                       for r in results if r["mover_id"] == c["id"]]} for c in found]
        if series not in ("digest", "saturday_live"):              # these two cover one day or hour, not the week's other posts
            year, week, _ = now.isocalendar()
            used = self.store.featured_game_ids(year, week)
            found = [{**c, "used_this_week": True} if c.get("game_id") in used else c for c in found]
        return {"series": series, "mart": mart, "period": self.period_for(series, all_rows), "candidates": found}

    def draw(self, series: str, cited: list[str]) -> list:
        """The series' graphics, from mart rows only (AG-09)."""
        as_of = self.store.now().replace(tzinfo=timezone.utc).astimezone(ZoneInfo(self.cfg["time"]["game_tz"])).date()
        rows = self.store.rows(data.mart_for(series))
        extra = [{"period": self.period_for(series, rows)}] if series in ("digest", "saturday_live") else self._extra(series)
        return render.render(series, rows, extra, cited, as_of, self.cfg)

    def _paths(self, stem: str, images: list) -> list[dict]:
        if self.image_dir is None:
            return []
        paths = [self.image_dir / f"{stem}{'' if i == 0 else f'-{i + 1}'}.png" for i in range(len(images))]
        return [{"path": str(p.relative_to(REPO)) if p.is_relative_to(REPO) else str(p), "sha256": img.sha256}
                for p, img in zip(paths, images)]

    def queue_post(self, series: str, platform: str, text: str, footnotes: list[dict], scheduled_for_utc: str) -> dict:
        mart = data.mart_for(series)
        limits = self.cfg["agent"]["platform_limits"]
        if platform not in limits:
            return {"status": "rejected", "reasons": [f"platform must be one of {sorted(limits)}"]}
        gate = self.gate_status(series)                                 # AG-03: a blocked series writes no post
        if gate["status"] == "blocked":
            return {"status": "rejected", "reasons": [f"the gate is blocked: {gate['rule']}"]}
        rows = {r["id"]: r for r in self.store.rows(mart)}
        if series == "movers":
            rows.update({r["id"]: r for r in self._extra(series)})
        reasons = validate_post(text, footnotes, rows, limits[platform])
        if reasons:
            return {"status": "rejected", "reasons": reasons}
        when = _utc(scheduled_for_utc)
        period = self.period_for(series, self.store.rows(mart), when)      # R-052: the period covered, not the ISO week of posting
        content_hash = hashlib.sha256(f"{series}|{platform}|{period}".encode()).hexdigest()
        sources = [{"id": f["id"], "game_id": rows[f["id"]].get("game_id"), "player_id": rows[f["id"]].get("athlete_id"),
                    "stat": f["stat"], "value": rows[f["id"]][f["stat"]]} for f in footnotes]
        goes_out = publish.publish_at(series, self.cfg, period, when)       # R-057: the series' publish time, Pacific, stored as UTC
        post_id = str(uuid.uuid4())
        images = self.draw(series, list(dict.fromkeys(str(f["id"]) for f in footnotes)))
        files = self._paths(post_id, images)
        post = {"post_id": post_id, "images": files, "run_id": self.run_id, "series": series, "platform": platform, "post_text": text,
                "post_len": len(text), "scheduled_for_utc": goes_out, "embargo_until_utc": goes_out, "review_status": "ready_for_review",
                "content_hash": content_hash, "source_rows": sources}
        if not self.store.insert_post(post):
            return {"status": "duplicate", "post_id": None, "content_hash": content_hash,
                    "reasons": [f"{series} already has a {platform} post for {period}"]}
        if files:
            self.image_dir.mkdir(parents=True, exist_ok=True)
            for f, img in zip(files, images):
                (REPO / f["path"]).write_bytes(img.png)
        return {"images": files, "status": "queued", "post_id": post["post_id"], "content_hash": content_hash, "period": period, "post_len": len(text),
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
