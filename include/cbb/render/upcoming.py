"""upcoming: a table of the best games coming up, by the mart's score_rank."""
from __future__ import annotations

from datetime import date

from cbb.render.style import HEADER_H, Canvas, Image, clock, day_label, ranked, table


def _net(v) -> str:
    return "—" if v is None else f"{v:+.1f}"


def _line(r: dict) -> tuple[str, str]:
    if not r.get("has_line"):
        return "no line yet", ""
    spread = "pick'em" if r["consensus_spread"] == 0 else f"{r['favorite']} -{r['spread_points']:g}"
    total = r.get("consensus_total")
    return spread, "" if total is None else f"total {total:g}"


def render(rows: list[dict], extra: list[dict], cited: list[str], as_of: date, cfg: dict) -> list[Image]:
    top = sorted((r for r in rows if r["game_date_local"] >= as_of.isoformat()), key=lambda r: r["score_rank"])
    top = top[:cfg["content"]["upcoming"]["top_n"]]
    c = Canvas(1200, HEADER_H + 34 + 68 * len(top) + 50, "Best games coming up", as_of)
    cells = [[(day_label(r["game_date_local"]), clock(r.get("tipoff_local"), r.get("start_time_tbd")) + " ET"),
              (ranked(r, "away"), ("vs. " if r.get("neutral_site") else "at ") + ranked(r, "home")),
              (_net(r.get("away_net_rating")), _net(r.get("home_net_rating"))), _line(r),
              r.get("tv") or r.get("streaming") or "—"] for r in top]
    table(c, 32, HEADER_H, [("Tip-off", 170, "left"), ("Matchup", 440, "left"), ("Net rating", 130, "right"),
                            ("Line", 250, "left"), ("TV", 146, "left")], cells, 68)
    c.text(32, c.height - 22, "Net rating: points per 100 possessions better than an average team, adjusted for opponents (top team first).",
           15, color="#666666")
    return [c.image()]
