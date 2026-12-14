# upcoming: 5 sample posts (FIXTURE, dry run, nothing queued)

## Sample 1: queued, 258 characters, attempts 2

```
Dec. 20 is loaded: No. 1 Houston vs. Florida State at 1 p.m. ET, No. 11 Virginia vs. No. 20 UConn at 3 p.m. ET, then No. 2 Illinois vs. Missouri at 7:30 p.m. ET. The AP's No. 1 and No. 2 both play, and Virginia-UConn is ranked vs. ranked. No line yet on any.
```

Why these:
- `373229`: AP No. 1 Houston in action vs. Florida State on a neutral floor
- `376066`: Highest matchup score; ranked vs. ranked, Virginia and UConn
- `373224`: AP No. 2 Illinois vs. Missouri on a neutral floor

Footnotes: `376066.game_date_local` = 2026-12-20; `373229.away_ap_rank` = 1; `373229.tipoff_local` = 2026-12-20T13:00:00; `376066.away_ap_rank` = 11; `376066.home_ap_rank` = 20; `376066.tipoff_local` = 2026-12-20T15:00:00; `373224.away_ap_rank` = 2; `373224.tipoff_local` = 2026-12-20T19:30:00

Rejected draft: Dec. 20 is loaded: No. 1 Houston vs. Florida State at 1 p.m. ET, No. 11 Virginia vs. No. 20 UConn at 3 p.m. ET, then No. 2 Illinois vs. Missouri at 7:30 p.m. ET. The AP's top two both play, and Virginia-UConn is ranked vs. ranked. No line yet on any.
- write numbers as digits, not 'two'

## Sample 2: queued, 202 characters, attempts 1

```
Dec. 19 on CBS is a ranked-team double: No. 5 Kansas vs. Ohio State at 12 p.m. ET, then No. 4 Michigan State vs. Gonzaga at 5 p.m. ET. Neutral floors, no line yet on either. Settle in for the afternoon.
```

Why these:
- `373220`: Ranked Kansas vs. Ohio State on a neutral floor, CBS midday window.
- `376034`: Ranked Michigan State vs. Gonzaga on a neutral floor, CBS afternoon window; pairs with the Kansas game as a CBS doubleheader.

Footnotes: `373220.game_date_local` = 2026-12-19; `373220.home_ap_rank` = 5; `373220.tipoff_local` = 2026-12-19T12:00:00; `376034.home_ap_rank` = 4; `376034.tipoff_local` = 2026-12-19T17:00:00

## Sample 3: queued, 248 characters, attempts 1

```
Dec. 19 has a night shift worth staying up for: No. 13 Arizona vs. Arkansas at 6:30 p.m. ET on ESPN. No. 7 St. John's hosts DePaul at 8:30 p.m. ET on Peacock. Then No. 19 BYU vs. San Diego State at 10 p.m. ET on USA Net. No line yet on any of them.
```

Why these:
- `373216`: Ranked No. 13 Arizona on a neutral floor against Arkansas, in the early evening window.
- `376014`: No. 7 St. John's at home against DePaul, the highest-ranked home team among unused rows.
- `376046`: No. 19 BYU vs. San Diego State in the late window on a neutral floor.

Footnotes: `373216.game_date_local` = 2026-12-19; `373216.home_ap_rank` = 13; `373216.tipoff_local` = 2026-12-19T18:30:00; `376014.home_ap_rank` = 7; `376014.tipoff_local` = 2026-12-19T20:30:00; `376046.away_ap_rank` = 19; `376046.tipoff_local` = 2026-12-19T22:00:00

## Sample 4: queued, 256 characters, attempts 2

```
Ranked home teams with a visitor coming to town.

Dec. 18: No. 15 Indiana hosts Missouri at 5:30 p.m. ET on FS1. No line yet.

Dec. 19: No. 21 Ole Miss hosts NC State at 7 p.m. ET on ESPNU. No line yet.

Both ranked teams get to play in their own building.
```

Why these:
- `373183`: Ranked Indiana at home against Missouri; not used in earlier samples.
- `376025`: Ranked Ole Miss at home against NC State; not used in earlier samples.

Footnotes: `373183.game_date_local` = 2026-12-18; `373183.home_ap_rank` = 15; `373183.tipoff_local` = 2026-12-18T17:30:00; `376025.game_date_local` = 2026-12-19; `376025.home_ap_rank` = 21; `376025.tipoff_local` = 2026-12-19T19:00:00

Rejected draft: Two ranked home teams have a visitor coming to town. /  / Dec. 18: No. 15 Indiana hosts Missouri at 5:30 p.m. ET on FS1. No line yet. /  / Dec. 19: No. 21 Ole Miss hosts NC State at 7 p.m. ET on ESPNU. No line yet. /  / Both ranked teams are playing in their own building.
- write numbers as digits, not 'Two'

## Sample 5: queued, 190 characters, attempts 1

```
Missouri's week is a gauntlet. Dec. 18: at No. 15 Indiana, 5:30 p.m. ET on FS1. Dec. 20: Missouri vs. No. 2 Illinois, 7:30 p.m. ET on ESPN2, in nobody's building. No line yet on either game.
```

Why these:
- `373183`: Missouri opens its week at Indiana, a ranked home team, on FS1.
- `373224`: Missouri then meets Illinois, ranked No. 2, at a neutral site. This gives a different angle: one team's week instead of a slate list.

Footnotes: `373183.game_date_local` = 2026-12-18; `373183.home_ap_rank` = 15; `373183.tipoff_local` = 2026-12-18T17:30:00; `373224.game_date_local` = 2026-12-20; `373224.away_ap_rank` = 2; `373224.tipoff_local` = 2026-12-20T19:30:00

