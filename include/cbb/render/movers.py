"""movers: the big moves in the latest poll, each with the results between the two polls."""
from __future__ import annotations

from datetime import date

from cbb.render.style import BLUE, HEADER_H, INK, MUTED, ORANGE, Canvas, Image, day_label


def _place(rank) -> str:
    return "unranked" if rank is None else f"No. {rank}"


def headline(m: dict) -> tuple[str, str, str]:
    if m["move"] == "entered":
        return "▲", f"{_place(None)} → {_place(m['rank'])}", "new"
    if m["move"] == "dropped_out":
        return "▼", f"{_place(m['prev_rank'])} → {_place(None)}", "out"
    up = m["places_gained"] > 0
    return "▲" if up else "▼", f"{_place(m['prev_rank'])} → {_place(m['rank'])}", f"{'up' if up else 'down'} {abs(m['places_gained'])}"


def result_line(g: dict) -> str:
    where = "at" if g["site"] == "away" else "vs."
    opponent = f"No. {g['opponent_rank']} {g['opponent']}" if g.get("opponent_rank") else g["opponent"]
    neutral = " (neutral)" if g["site"] == "neutral" else ""
    return f"{g['result']}  {g['team_score']}–{g['opponent_score']}  {where} {opponent}{neutral}"


def size(m: dict) -> int:
    """How big a move is. Entering or leaving counts from just outside the poll (No. 26)."""
    if m["places_gained"] is not None:
        return abs(m["places_gained"])
    return 26 - (m["rank"] or m["prev_rank"])


def movers_shown(rows: list[dict], cited: list[str], n: int) -> list[dict]:
    """The cited teams first, then the other biggest moves of the same poll."""
    teams = [":".join(i.split(":")[:2]) for i in cited]
    poll = teams[0].split(":")[0] if teams else "AP Top 25"
    moved = [r for r in rows if r["poll_type"] == poll and r["move"] != "unchanged"]
    moved.sort(key=lambda r: (r["id"] not in teams, -size(r), r["rank"] or 99, r["id"]))
    return moved[:n]


def render(rows: list[dict], extra: list[dict], cited: list[str], as_of: date, cfg: dict) -> list[Image]:
    shown = movers_shown(rows, cited, cfg["agent"]["graphic"]["movers_rows"])
    games = [sorted((g for g in extra if g["mover_id"] == m["id"]), key=lambda g: g["game_date_local"]) for m in shown]
    height = HEADER_H + sum(56 + 30 * max(1, len(g)) + 14 for g in games) + 20
    poll = shown[0] if shown else {"poll_type": "AP Top 25", "poll_date": as_of.isoformat()}
    c = Canvas(1000, height, f"{poll['poll_type']}: biggest moves, {day_label(poll['poll_date'])} poll", as_of)
    y = HEADER_H
    for m, played in zip(shown, games):
        arrow, path, change = headline(m)
        color = BLUE if arrow == "▲" else ORANGE
        c.rule(32, 968, y)
        c.rect(32, y + 12, 8, 34 + 30 * max(1, len(played)), color)
        c.text(58, y + 30, m["team"], 27, weight="bold", max_width=400)
        c.text(480, y + 30, path, 23, color=INK)
        c.text(968, y + 30, f"{arrow} {change}", 23, color=INK, weight="bold", ha="right")
        lines = [result_line(g) for g in played] or ["no games between the two polls"]
        for k, line in enumerate(lines):
            c.text(58, y + 64 + 30 * k, line, 19, color=INK if played else MUTED, max_width=900)
        y += 56 + 30 * max(1, len(played)) + 14
    return [c.image()]
