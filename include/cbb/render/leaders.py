"""leaders: one table per category the post cites, with each player's other numbers beside the one being ranked."""
from __future__ import annotations

from datetime import date

from cbb.render.style import HEADER_H, Canvas, Image, table

CATEGORIES = {"points_per_game": ("Points per game", "ppg"), "rebounds_per_game": ("Rebounds per game", "rpg"),
              "assists_per_game": ("Assists per game", "apg"), "threes_made_per_game": ("Threes made per game", "threes_pg"),
              "true_shooting_pct": ("True shooting", "ts_pct")}
STATS = [("G", "games"), ("MPG", "mpg"), ("PPG", "ppg"), ("RPG", "rpg"), ("APG", "apg"), ("3PM", "threes_pg"), ("FG%", "fg_pct"), ("TS%", "ts_pct")]


def cell(key: str, v) -> str:
    if v is None:
        return "—"
    if key in ("fg_pct", "ts_pct"):
        return f"{100 * v:.1f}"
    return str(v) if key == "games" else f"{v:.1f}"


def render(rows: list[dict], extra: list[dict], cited: list[str], as_of: date, cfg: dict) -> list[Image]:
    n = cfg["agent"]["graphic"]["leaders_rows"]
    wanted = list(dict.fromkeys(i.split(":")[0] for i in cited)) or list(CATEGORIES)
    tables = []
    for cat in wanted:
        in_cat = sorted((r for r in rows if r["category"] == cat), key=lambda r: (r["leader_rank"], r["player_name"]))
        keep = [r for r in in_cat if r["leader_rank"] <= n]
        tables.append((cat, keep[:n + 3]))              # ties share a rank; a long tie is cut after a few rows
    height = HEADER_H + sum(50 + 34 + 62 * len(t) + 24 for _, t in tables) + 16
    c = Canvas(1200, height, "Stat leaders, season to date", as_of)
    y = HEADER_H
    for cat, players in tables:
        title, key = CATEGORIES[cat]
        c.text(32, y + 24, title, 26, weight="bold")
        columns = [("#", 56, "right"), ("Player", 360, "left")] + [(h, 90, "right") for h, _ in STATS]
        cells = [[str(r["leader_rank"]), (r["player_name"], r["team"])] + [cell(k, r.get(k)) for _, k in STATS] for r in players]
        shown = {(r["leader_rank"], cell(key, r.get(key))) for r in players}
        if key not in ("ts_pct",) and len({v for _, v in shown}) < len(shown):     # two ranks would print the same number
            for row, r in zip(cells, players):
                row[2 + [k for _, k in STATS].index(key)] = f"{r['value']:.2f}"
        table(c, 32, y + 50, columns, cells, 62, highlight=2 + [k for _, k in STATS].index(key))
        y += 50 + 34 + 62 * len(players) + 24
    return [c.image()]
