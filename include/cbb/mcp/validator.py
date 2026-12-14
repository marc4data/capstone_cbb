"""AG-04: every number in a post is footnoted, and every footnote equals the value in the mart row it names."""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_FIXED_PHRASES = re.compile(r"\b(?:(?:AP )?top[- ]25|(?:3|three)-point(?:ers?)?)\b", re.I)
_NUMBER_WORDS = re.compile(r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
                           r"eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|dozen|"
                           r"(?:second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)-ranked)\b", re.I)
_NUMBER = re.compile(r"\d+:\d{2}|\d*\.\d+|\d+")
_SUPERLATIVE = re.compile(r"\b(best|most|highest|biggest|largest|lowest|top|leads?|leading|leaders?)\b", re.I)
_UNSUPPORTED = re.compile(r"\b(unbeaten|undefeated|record-(?:high|breaking)|career[- ]high|season[- ]high|role players?|bracket[- ]busters?|march madness)\b", re.I)
_NO_LINE = re.compile(r"\bno (?:betting )?(?:lines?|spreads?|odds)\b", re.I)
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_MONTH_DAY = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2})\b")
RANK_STATS = {"leader_rank", "slate_rank", "matchup_score", "points_z", "places_gained", "rank", "prev_rank",
              "home_ap_rank", "away_ap_rank", "home_coaches_rank", "away_coaches_rank", "spread", "spread_points",
              "opponent_rank", "score_rank", "day_rank"}
SHARE_STATS = ("fg_pct", "ts_pct")
SHARE_CATEGORY = "true_shooting_pct"


def _decimal(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def footnote_matches(row_value, claimed) -> bool:
    """Is the footnote's value the mart's value (numbers may be rounded to the decimals written)?"""
    if row_value is None:
        return False
    if isinstance(row_value, bool):
        return str(claimed).lower() == str(row_value).lower()
    if isinstance(row_value, (int, float)):
        want, got = _decimal(row_value), _decimal(claimed)
        if got is None:
            return False
        places = -got.as_tuple().exponent if got.as_tuple().exponent < 0 else 0
        return want.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP) == got
    return str(claimed).strip() == str(row_value)


def _supports(token: str, after: str, stat: str, row: dict) -> bool:
    value = row.get(stat)
    if isinstance(value, str):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):                  # a date: its day, month or year
            d = date.fromisoformat(value)
            return token.isdigit() and int(token) in (d.day, d.month, d.year)
        if re.match(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", value):       # a tip-off time
            t = datetime.fromisoformat(value)
            half = re.match(r"\s*([ap])\.?m", after, re.I)
            if half and half.group(1).lower() != ("p" if t.hour >= 12 else "a"):
                return False
            hour = t.hour % 12 or 12
            if ":" in token:
                return token in (f"{hour}:{t.minute:02d}", f"{t.hour}:{t.minute:02d}")
            return bool(half) and t.minute == 0 and token == str(hour)
        return False
    if isinstance(value, bool) or not isinstance(value, (int, float)) or ":" in token:
        return False
    number = abs(_decimal(value))
    share = stat in SHARE_STATS or (row.get("category") == SHARE_CATEGORY and stat == "value")
    if after.startswith("%"):
        if not share:
            return False
        number *= 100
    elif share and not token.startswith((".", "0.")):
        return False
    got = Decimal(token)
    places = len(token.split(".")[1]) if "." in token else 0
    if places == 0:
        return number == got                                           # a whole number is never a rounding
    return number.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP) == got


def _says_home(text: str, team: str) -> bool:
    """Does the text put a game in this team's building? ("at X", "X hosts", "visits X")"""
    name = rf"(?:No\. \d+ )?{re.escape(team)}(?!\w)"
    return bool(re.search(rf"\b(?:at|visits?|visiting) {name}|(?<!\w){re.escape(team)} (?:hosts?|welcomes?)\b", text))


def validate_post(text: str, footnotes: list[dict], rows: dict[str, dict], limit: int) -> list[str]:
    """Reasons to reject the post; an empty list means it may be queued."""
    reasons: list[str] = []
    if not text.strip():
        return ["the post is empty"]
    if len(text) > limit:
        reasons.append(f"the post is {len(text)} characters, over the limit of {limit}")
    good: list[tuple[str, dict]] = []
    cited: list[dict] = []
    if not footnotes:
        reasons.append("a post needs at least one footnote")
    for f in footnotes:
        row = rows.get(str(f.get("id")))
        stat = f.get("stat")
        if row is None:
            reasons.append(f"footnote names id {f.get('id')!r}, which is not a row of this series' mart")
        elif stat not in row:
            reasons.append(f"footnote names stat {stat!r}, which row {f.get('id')} does not have")
        elif not footnote_matches(row[stat], f.get("value")):
            reasons.append(f"footnote {f.get('id')}.{stat} says {f.get('value')!r} but the mart has {row[stat]!r}")
        else:
            good.append((stat, row))
            cited.append(row)
    body = _FIXED_PHRASES.sub(" ", text)
    for r in cited:                                  # a channel name from the row ("ESPN2", "FS1") is a name, not a number
        for column in ("where_to_watch", "tv", "streaming"):
            for channel in str(r.get(column) or "").split(", "):
                if channel:
                    body = re.sub(rf"(?<!\w){re.escape(channel)}(?!\w)", " ", body)
    for word in _NUMBER_WORDS.findall(body):
        reasons.append(f"write numbers as digits, not {word!r}")
    for month, day in _MONTH_DAY.findall(body):
        m = _MONTHS.index(month.lower()) + 1
        if not any(isinstance(r.get(s), str) and re.match(rf"\d{{4}}-{m:02d}-{int(day):02d}", r[s]) for s, r in good):
            reasons.append(f"the date {month} {day} has no footnote")
    for match in _NUMBER.finditer(body):
        token, after = match.group(), body[match.end():match.end() + 6]
        if not any(_supports(token, after, stat, row) for stat, row in good):
            reasons.append(f"the number {token!r} has no matching footnote")
    for word in _UNSUPPORTED.findall(body):
        reasons.append(f"{word!r} is a claim no mart column supports")
    if _SUPERLATIVE.search(body) and not any(stat in RANK_STATS for stat, _ in good):
        reasons.append("a superlative needs a footnote for the rank or score it rests on")
    for r in cited:
        if r.get("neutral_site") and _says_home(text, r["home_team"]):
            reasons.append(f"{r['away_team']} and {r['home_team']} play at a neutral site: write 'vs.'; nobody hosts or visits")
            break
    if any(r.get("has_line") is False for r in cited) and not _NO_LINE.search(text):
        reasons.append("a cited game has no betting line yet: say 'no line yet', never leave it out")
    return reasons
