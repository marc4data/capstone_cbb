"""R-044, AG-09: the post graphics. Each renderer is a pure function from mart rows to PNGs; nothing here calls a model."""
from __future__ import annotations

from datetime import date

from cbb.render import digest, leaders, movers, saturday, slate, standouts, upcoming
from cbb.render.style import Image

RENDERERS = {"slate": slate.render, "upcoming": upcoming.render, "leaders": leaders.render, "standouts": standouts.render,
             "movers": movers.render, "digest": digest.render, "saturday_live": saturday.render}


def render(series: str, rows: list[dict], extra: list[dict], cited: list[str], as_of: date, cfg: dict) -> list[Image]:
    """`rows` are the series' mart rows, `extra` its companion mart (movers' results, standouts' game logs), `cited` the
    candidate ids the post footnotes."""
    return RENDERERS[series](rows, extra, cited, as_of, cfg)
