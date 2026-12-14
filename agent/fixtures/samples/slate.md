# slate: 5 sample posts (FIXTURE, dry run, nothing queued)

## Sample 1: queued, 222 characters, attempts 1

```
Dec. 20 is stacked, all on neutral floors: No. 1 Houston vs. Florida State, 1 p.m. ET, ESPN2. No. 11 Virginia vs. No. 20 UConn, 3 p.m. ET, ESPN. No. 2 Illinois vs. Missouri, 7:30 p.m. ET, ESPN2. No line yet on any of them.
```

Why these:
- `373229`: No. 1 Houston in a neutral-site game, anchors the Dec. 20 slate
- `376066`: Slate rank 1: ranked Virginia vs. UConn at a neutral site
- `373224`: No. 2 Illinois vs. Missouri, neutral site, prime-time cap to the day

Footnotes: `373229.game_date_local` = 2026-12-20; `373229.away_ap_rank` = 1; `373229.tipoff_local` = 2026-12-20T13:00:00; `376066.away_ap_rank` = 11; `376066.home_ap_rank` = 20; `376066.tipoff_local` = 2026-12-20T15:00:00; `373224.away_ap_rank` = 2; `373224.tipoff_local` = 2026-12-20T19:30:00

## Sample 2: queued, 207 characters, attempts 1

```
CBS doubleheader on Dec. 19: No. 5 Kansas vs. Ohio State at 12 p.m. ET, then No. 4 Michigan State vs. Gonzaga at 5 p.m. ET. Both are on neutral floors, and there's no line yet on either. Clear the afternoon.
```

Why these:
- `373220`: Ranked home-listed team Kansas in a neutral-site game on CBS, midday tip.
- `376034`: No. 4 Michigan State vs. Gonzaga on neutral floor, CBS, pairs with the Kansas game as a doubleheader.

Footnotes: `373220.game_date_local` = 2026-12-19; `373220.home_ap_rank` = 5; `373220.tipoff_local` = 2026-12-19T12:00:00; `376034.home_ap_rank` = 4; `376034.tipoff_local` = 2026-12-19T17:00:00

## Sample 3: queued, 237 characters, attempts 1

```
Weekend watch list, no line yet on any of these:

Dec. 18, 5:30 p.m. ET: No. 15 Indiana hosts Missouri on FS1.

Dec. 19, 6:30 p.m. ET: No. 13 Arizona vs. Arkansas on ESPN.

Dec. 19, 8:30 p.m. ET: No. 7 St. John's hosts DePaul on Peacock.
```

Why these:
- `373183`: Ranked Indiana hosts Missouri in a true home game on FS1; opens the weekend.
- `373216`: Ranked Arizona meets Arkansas at a neutral site on ESPN.
- `376014`: No. 7 St. John's hosts DePaul in the late Saturday slot on Peacock.

Footnotes: `373183.game_date_local` = 2026-12-18; `373183.tipoff_local` = 2026-12-18T17:30:00; `373183.home_ap_rank` = 15; `373216.game_date_local` = 2026-12-19; `373216.tipoff_local` = 2026-12-19T18:30:00; `373216.home_ap_rank` = 13; `376014.game_date_local` = 2026-12-19; `376014.tipoff_local` = 2026-12-19T20:30:00; `376014.home_ap_rank` = 7

## Sample 4: queued, 187 characters, attempts 1

```
Weekend watch list, Dec. 19: No. 21 Ole Miss hosts NC State at 7 p.m. ET on ESPNU. Then night owls get San Diego State vs. No. 19 BYU at 10 p.m. ET on USA Net. No line yet on either game.
```

Why these:
- `376025`: Ranked home team (Ole Miss) in a true home game, an evening tip on ESPNU; different from rows already used.
- `376046`: Ranked BYU in a neutral-site late-night game, giving a second-wave option to the slate.

Footnotes: `376025.game_date_local` = 2026-12-19; `376025.home_ap_rank` = 21; `376025.tipoff_local` = 2026-12-19T19:00:00; `376046.away_ap_rank` = 19; `376046.tipoff_local` = 2026-12-19T22:00:00

## Sample 5: queued, 203 characters, attempts 2

```
Dec. 20 brings the AP's No. 1 and No. 2 teams. No. 1 Houston vs. Florida State tips at 1 p.m. ET on ESPN2. Then No. 2 Illinois vs. Missouri goes at 7:30 p.m. ET, also on ESPN2. No line yet on either one.
```

Why these:
- `373229`: No. 1 Houston (AP) vs. Florida State at a neutral site, Dec. 20 early window.
- `373224`: No. 2 Illinois (AP) vs. Missouri at a neutral site, Dec. 20 night game. Pairing the AP's No. 1 and No. 2 is a new angle.

Footnotes: `373229.game_date_local` = 2026-12-20; `373229.away_ap_rank` = 1; `373229.tipoff_local` = 2026-12-20T13:00:00; `373224.away_ap_rank` = 2; `373224.tipoff_local` = 2026-12-20T19:30:00

Rejected draft: Dec. 20 brings the top two teams in the AP poll. No. 1 Houston vs. Florida State tips at 1 p.m. ET on ESPN2. Then No. 2 Illinois vs. Missouri goes at 7:30 p.m. ET, also on ESPN2. No line yet on either one.
- write numbers as digits, not 'two'

