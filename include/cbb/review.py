"""R-011: a human reviews a queued post. One function, two callers: the app's buttons and scripts/review_post.py."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from cbb import queries
from cbb.publish import sha256_text

DECISIONS = {"approve": "approved", "reject": "rejected"}


class NotReviewable(RuntimeError):
    """The post does not exist, or is no longer ready_for_review."""


def review_post(cur, db: str, ops: str, post_id: str, decision: str, reason: str = "", source: str = "manual") -> dict:
    """Approve or reject one post and log it. A rejection frees the series' weekly slot (R-044) and needs a reason."""
    if decision not in DECISIONS:
        raise ValueError(f"decision must be one of {sorted(DECISIONS)}")
    reason = (reason or "").strip()
    if decision == "reject" and not reason:
        raise ValueError("a rejection needs a reason")
    cur.execute(queries.post_for_review(db, ops), (post_id,))
    row = cur.fetchone()
    if row is None:
        raise NotReviewable(f"no post {post_id}")
    series, before, text = row
    status = DECISIONS[decision]
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if decision == "approve":                                       # R-057: approval pins the exact text, so a later edit cannot be published
        cur.execute(queries.approve_post(db, ops), (now, sha256_text(text), post_id, text))
    else:
        cur.execute(queries.set_review_status(db, ops), (status, post_id))
    if cur.rowcount != 1:
        raise NotReviewable(f"post {post_id} is {before}: only a ready_for_review post can be {status}")
    run_id = f"{source}-{uuid.uuid4()}"
    cur.execute(queries.insert_action(db, ops),
                (run_id, now, series, json.dumps({"dag": source, "from": before}),
                 json.dumps({"post_id": post_id, "reason": reason}), "human_review", status, "", "", 0, 0))
    return {"post_id": post_id, "series": series, "review_status": status, "run_id": run_id}
