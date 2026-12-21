"""digest: yesterday's notable finals, the cited games first and then the best by matchup_score (R-053)."""
from __future__ import annotations

from datetime import date

from cbb.render.style import HEADER_H, Canvas, Image, ranked, table

MAX_ROWS = 8


def _score(r: dict) -> tuple[str, str]:
    home_won = r["home_points"] > r["away_points"]
    win, lose = ("home", "away") if home_won else ("away", "home")
    return (f"{ranked(r, win)} {r[f'{win}_points']}", f"{ranked(r, lose)} {r[f'{lose}_points']}")


def _note(r: dict) -> str:
    if r.get("is_upset"):
        return f"Upset: the favorite lost by {r['margin']}, line {r['upset_spread']:g}"
    return f"Decided by {r['margin']}"


def pick(rows: list[dict], cited: list[str], day: str) -> list[dict]:
    """The day's rows to draw: every cited game, then the best by matchup_score, up to MAX_ROWS."""
    today = [r for r in rows if r["game_date_pt"] == day]
    chosen = [r for r in today if r["id"] in cited]
    rest = sorted((r for r in today if r["id"] not in cited), key=lambda r: r["day_rank"])
    return (chosen + rest)[:MAX_ROWS]


def render(rows: list[dict], extra: list[dict], cited: list[str], as_of: date, cfg: dict) -> list[Image]:
    day = extra[0]["period"].split(":", 1)[1]
    top = pick(rows, cited, day)
    played = date.fromisoformat(day)
    c = Canvas(1200, HEADER_H + 34 + 68 * len(top) + 50, f"Final scores, {played:%A} {played:%b} {played.day}", played)
    cells = [[_score(r), (r.get("top_scorer") or "—", f"{r['top_scorer_points']} points, {r['top_scorer_team']}" if r.get("top_scorer") else ""),
              _note(r), f"{r['matchup_score']:.1f}"] for r in top]
    table(c, 32, HEADER_H, [("Final (winner first)", 460, "left"), ("Top scorer", 320, "left"), ("Result", 290, "left"),
                            ("Score", 78, "right")], cells, 68)
    c.text(32, c.height - 22, "Score: how good a game it was on paper (team strength, closeness of the line, polls); 100 is the best possible.",
           15, color="#666666")
    return [c.image()]
