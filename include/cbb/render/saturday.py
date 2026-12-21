"""saturday_live: Saturday so far, from the latest snapshot: finals (new ones first), then the close games still being played (R-054)."""
from __future__ import annotations

from datetime import date

from cbb.render.style import HEADER_H, Canvas, Image, ranked, table

MAX_ROWS = 9


def _line(r: dict) -> tuple[str, str]:
    if r["final"]:
        home_won = r["home_points"] > r["away_points"]
        win, lose = ("home", "away") if home_won else ("away", "home")
        return (f"{ranked(r, win)} {r[f'{win}_points']}", f"{ranked(r, lose)} {r[f'{lose}_points']}")
    return (ranked(r, "away") + f" {r['away_points']}", ranked(r, "home") + f" {r['home_points']}")


def _status(r: dict) -> str:
    if r["final"]:
        return "Upset" if r.get("is_upset") else ("New final" if r.get("new_final") else "Final")
    return f"In progress, {r['margin']} apart" if r.get("close_game") else "In progress"


def pick(rows: list[dict], cited: list[str]) -> list[dict]:
    live = [r for r in rows if r["final"] or r["in_progress"]]
    order = sorted(live, key=lambda r: (r["id"] not in cited, not r["is_upset"], not r["new_final"], not r["close_game"],
                                        -(r["matchup_score"] or 0), r["id"]))
    return order[:MAX_ROWS]


def render(rows: list[dict], extra: list[dict], cited: list[str], as_of: date, cfg: dict) -> list[Image]:
    day = extra[0]["period"].split(":", 1)[1] if extra else ""
    top = pick(rows, cited)
    played = date.fromisoformat(day[:10]) if day else as_of
    done = rows[0]["finals_so_far"] if rows else 0
    total = rows[0]["games_today"] if rows else 0
    c = Canvas(1200, HEADER_H + 34 + 68 * max(len(top), 1) + 50, f"Saturday so far: {done} of {total} games final", played)
    cells = [[_line(r), _status(r), f"{r['matchup_score']:.1f}" if r.get("matchup_score") is not None else "—"] for r in top]
    table(c, 32, HEADER_H, [("Game", 700, "left"), ("Status", 330, "left"), ("Score", 108, "right")], cells, 68)
    c.text(32, c.height - 22, "From the latest hourly snapshot of the CollegeBasketballData.com games endpoint; ranks and lines from the 4 AM load.",
           15, color="#666666")
    return [c.image()]
