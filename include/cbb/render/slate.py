"""slate: one chart per game day, tip-off time across, where to watch down, one block per game."""
from __future__ import annotations

from datetime import date

from cbb.render.style import BLUE, BLUE_TINT, HEADER_H, MUTED, ORANGE, ORANGE_TINT, RULE, Canvas, Image, clock, day_label, ranked

OTHER = "Streaming / other"
CHANNEL_ORDER = ["CBS", "Fox", "NBC", "ABC", "ESPN", "ESPN2", "ESPNU", "FS1", "TNT", "TBS", "truTV", "USA Net", "CBSSN", "NBCSN",
                 "BTN", "SEC Network", "ACC Network", "ACCNX", "CW", "Peacock"]
WIDTH, LEFT, RIGHT, LANE_H, GAME_H = 1800, 220, 32, 70, 2.0


def _hour(r: dict) -> float:
    return int(r["tipoff_local"][11:13]) + int(r["tipoff_local"][14:16]) / 60


def _channel(r: dict) -> str:
    tv = r.get("tv")
    return tv.split(", ")[0] if tv else OTHER


def _order(name: str):
    return (name == OTHER, CHANNEL_ORDER.index(name) if name in CHANNEL_ORDER else len(CHANNEL_ORDER), name)


def _lanes(games: list[dict]) -> list[list[dict]]:
    """Games on one channel that overlap go on separate lines."""
    lanes: list[list[dict]] = []
    for g in sorted(games, key=lambda g: (_hour(g), g["day_rank"])):
        lane = next((l for l in lanes if _hour(l[-1]) + GAME_H <= _hour(g)), None)
        lane.append(g) if lane else lanes.append([g])
    return lanes


def _day(day: str, games: list[dict], as_of: date) -> Image:
    timed = [g for g in games if not g.get("start_time_tbd") and g.get("tipoff_local")]
    untimed = [g for g in games if g not in timed]
    channels = {name: _lanes([g for g in timed if _channel(g) == name]) for name in sorted({_channel(g) for g in timed}, key=_order)}
    start = int(min((_hour(g) for g in timed), default=12))
    end = int(max((_hour(g) for g in timed), default=21) + GAME_H + 0.99)
    px = (WIDTH - LEFT - RIGHT) / (end - start)
    top = HEADER_H + 40
    lanes = sum(len(l) for l in channels.values())
    c = Canvas(WIDTH, top + lanes * LANE_H + 40 + 28 * len(untimed) + 20, f"{day_label(day)}: the slate ({len(games)} games)", as_of)
    for h in range(start, end + 1):
        x = LEFT + (h - start) * px
        c.ax.plot([x, x], [top, top + lanes * LANE_H], color=RULE, linewidth=1, zorder=0)
        if h < end:
            c.text(x, top - 16, f"{h % 12 or 12} {'PM' if 12 <= h < 24 else 'AM'}", 17, color=MUTED, ha="center")
    y = top
    for name, rows in channels.items():
        c.rule(32, WIDTH - RIGHT, y, "#999999")
        c.text(32, y + len(rows) * LANE_H / 2, name, 21, weight="bold", max_width=LEFT - 50)
        for lane in rows:
            for g in lane:
                x, w = LEFT + (_hour(g) - start) * px, GAME_H * px - 4
                both = g.get("home_ap_rank") and g.get("away_ap_rank")
                c.rect(x + 2, y + 4, w, LANE_H - 8, ORANGE_TINT if both else BLUE_TINT)
                c.rect(x + 2, y + 4, 5, LANE_H - 8, ORANGE if both else BLUE)
                c.text(x + 14, y + 23, f"{clock(g['tipoff_local'])}  {ranked(g, 'away')}", 17, weight="bold", max_width=w - 18)
                service = f"  ·  {g['where_to_watch']}" if name == OTHER and g.get("where_to_watch") else ""
                c.text(x + 14, y + 47, ("vs. " if g.get("neutral_site") else "at ") + ranked(g, "home") + service, 17, max_width=w - 18)
            y += LANE_H
    c.rule(32, WIDTH - RIGHT, y, "#999999")
    y += 26
    for g in untimed:
        c.text(32, y, f"Time TBD: {ranked(g, 'away')} {'vs.' if g.get('neutral_site') else 'at'} {ranked(g, 'home')} "
                      f"({g.get('where_to_watch') or 'no listing'})", 17)
        y += 28
    marked = any(g.get("home_ap_rank") and g.get("away_ap_rank") for g in timed)
    c.text(32, c.height - 20, "Times Eastern." + (" Orange: both teams in the AP Top 25." if marked else ""), 15, color=MUTED)
    return c.image()


def days_shown(rows: list[dict], as_of: date) -> list[str]:
    return sorted({r["game_date_local"] for r in rows if r["game_date_local"] >= as_of.isoformat()})


def render(rows: list[dict], extra: list[dict], cited: list[str], as_of: date, cfg: dict) -> list[Image]:
    days = days_shown(rows, as_of)
    first = {r["game_date_local"] for r in rows if r["id"] in cited}       # the day the post talks about comes first
    return [_day(d, [r for r in rows if r["game_date_local"] == d], as_of) for d in sorted(days, key=lambda d: (d not in first, d))]
