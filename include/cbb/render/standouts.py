"""standouts: each player's points game by game, against the average and spread of the games before each one."""
from __future__ import annotations

from datetime import date

from cbb.render.style import BLUE, DPI, HEADER_H, MUTED, ORANGE, Canvas, Image

WIDTH, PANEL_W, PANEL_H = 1200, 600, 430
NAN = float("nan")


def players_shown(rows: list[dict], cited: list[str], n: int) -> list[dict]:
    players = sorted((r for r in rows if r["candidate_type"] == "player_game"), key=lambda r: (-r["points_z"], r["id"]))
    named = [r for r in players if r["id"] in cited]
    return (named or players)[:n]


def render(rows: list[dict], extra: list[dict], cited: list[str], as_of: date, cfg: dict) -> list[Image]:
    shown = players_shown(rows, cited, cfg["agent"]["graphic"]["standouts_panels"])
    cols = 2 if len(shown) > 1 else 1
    rows_of_panels = (len(shown) + 1) // 2 if len(shown) > 1 else 1
    height = HEADER_H + 30 + PANEL_H * rows_of_panels + 10
    c = Canvas(WIDTH, height, "Standouts: far above their own average", as_of)
    c.text(32, HEADER_H + 8, "Points by game. Dashed: average of the games before. Shading: ±1 and ±2 standard deviations. Orange: the big game.",
           17, color=MUTED, max_width=WIDTH - 64)
    for i, p in enumerate(shown):
        log = sorted((g for g in extra if g["candidate_id"] == p["id"]), key=lambda g: (g["game_date_local"], g["game_id"]))
        left = (i % cols) * PANEL_W + (0 if cols == 2 else (WIDTH - PANEL_W) / 2)
        top = HEADER_H + 30 + (i // 2) * PANEL_H
        c.text(left + 40, top + 28, f"{p['player_name']}, {p['team']}", 24, weight="bold", max_width=PANEL_W - 60)
        c.text(left + 40, top + 60, f"{p['points']} points vs. {p['opponent']}; averaged {p['season_avg_before']:.1f} before", 18,
               max_width=PANEL_W - 60)
        ax = c.fig.add_axes(((left + 60) / WIDTH, 1 - (top + PANEL_H - 45) / height, (PANEL_W - 90) / WIDTH, (PANEL_H - 135) / height))
        x = list(range(len(log)))
        mean = [NAN if g["mean_before"] is None else g["mean_before"] for g in log]
        sd = [NAN if g["sd_before"] is None else g["sd_before"] for g in log]
        for k, alpha in ((2, 0.10), (1, 0.18)):
            ax.fill_between(x, [max(0, m - k * s) for m, s in zip(mean, sd)], [m + k * s for m, s in zip(mean, sd)],
                            color=BLUE, alpha=alpha, linewidth=0)
        ax.plot(x, mean, color=MUTED, linewidth=2, linestyle="--")
        ax.plot(x, [g["points"] for g in log], color=BLUE, linewidth=2, marker="o", markersize=6, gid="points")
        for k, g in enumerate(log):
            if g["is_standout"]:
                ax.plot([k], [g["points"]], marker="o", markersize=13, color=ORANGE, linestyle="none")
                ax.annotate(f"{g['points']}", (k, g["points"]), textcoords="offset points", xytext=(0, 12), ha="center",
                            fontsize=15, fontweight="bold")
        ax.set_ylim(0, max([g["points"] for g in log] + [m + 2 * s for m, s in zip(mean, sd) if m == m and s == s]) * 1.15)
        step = max(1, (len(log) + 5) // 6)
        ax.set_xticks(x[::-1][::step][::-1])
        ax.set_xticklabels([f"{int(g['game_date_local'][5:7])}/{int(g['game_date_local'][8:10])}" for g in log][::-1][::step][::-1])
        ax.tick_params(labelsize=14 * 72 / DPI, colors=MUTED, length=0)
        ax.grid(axis="y", color="#e5e5e5", linewidth=1)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
    return [c.image()]
