# slate: 5 sample posts (FIXTURE, dry run, nothing queued)

## Sample 1: queued, 251 characters, attempts 3

```
Plan Dec. 20 around a matinee and a nightcap. At 3 p.m. ET on ESPN, AP No. 16 UConn vs. Virginia, No. 10, no line yet. Then at 7:30 p.m. ET on ESPN2, AP No. 1 Illinois vs. Missouri, no line yet. Both are neutral-site games, so neither team is at home.
```

Why these:
- `376066`: Top slate-ranked game, two AP-ranked teams, afternoon window on ESPN.
- `373224`: AP No. 1 Illinois in the evening window on ESPN2, giving a second window to plan around.

![slate sample 1](slate-1.png)
![slate sample 1](slate-1-2.png)
![slate sample 1](slate-1-3.png)

Footnotes: `376066.game_date_local` = 2026-12-20; `376066.tipoff_local` = 2026-12-20T15:00:00; `376066.home_ap_rank` = 16; `376066.away_ap_rank` = 10; `373224.tipoff_local` = 2026-12-20T19:30:00; `373224.away_ap_rank` = 1

Rejected draft: Plan Dec. 20 around two windows. At 3 p.m. ET on ESPN, AP No. 16 UConn vs. Virginia, No. 10, no line yet. Then at 7:30 p.m. ET on ESPN2, AP No. 1 Illinois vs. Missouri, no line yet. Both are neutral-site games, so neither team is at home.
- write numbers as digits, not 'two'

Rejected draft: Plan Dec. 20 around 2 windows. At 3 p.m. ET on ESPN, AP No. 16 UConn vs. Virginia, No. 10, no line yet. Then at 7:30 p.m. ET on ESPN2, AP No. 1 Illinois vs. Missouri, no line yet. Both are neutral-site games, so neither team is at home.
- the number '2' has no matching footnote

## Sample 2: queued, 260 characters, attempts 1

```
Saturday, Dec. 19 is a one-channel plan. CBS has No. 12 Kansas vs. Ohio State at 12 p.m. ET, then No. 4 Michigan State vs. Gonzaga at 5 p.m. ET. Both are on neutral floors, with no line yet on either. Settle in for a ranked game at lunch and another by dinner.
```

Why these:
- `373220`: Saturday noon CBS window: ranked Kansas vs. Ohio State, neutral site, no line yet.
- `376034`: Saturday 5 p.m. CBS: No. 4 Michigan State vs. Gonzaga, neutral site, same channel as the noon game.

![slate sample 2](slate-2.png)
![slate sample 2](slate-2-2.png)
![slate sample 2](slate-2-3.png)

Footnotes: `373220.game_date_local` = 2026-12-19; `373220.home_ap_rank` = 12; `373220.tipoff_local` = 2026-12-19T12:00:00; `376034.home_ap_rank` = 4; `376034.tipoff_local` = 2026-12-19T17:00:00

## Sample 3: queued, 236 characters, attempts 1

```
Plan your Dec. 19 evening around a back-to-back: Ole Miss (No. 20) hosts NC State at 7 p.m. ET on ESPNU, then St. John's (No. 14) hosts DePaul at 8:30 p.m. ET on Peacock. Both ranked teams are at home, and there's no line yet on either.
```

Why these:
- `376025`: Evening window on Dec. 19: ranked Ole Miss at home vs. NC State on ESPNU, no line yet.
- `376014`: Follows right after at 8:30 p.m. ET on Peacock: ranked St. John's hosts DePaul, so one evening covers both.

![slate sample 3](slate-3.png)
![slate sample 3](slate-3-2.png)
![slate sample 3](slate-3-3.png)

Footnotes: `376025.game_date_local` = 2026-12-19; `376025.home_ap_rank` = 20; `376025.tipoff_local` = 2026-12-19T19:00:00; `376014.home_ap_rank` = 14; `376014.tipoff_local` = 2026-12-19T20:30:00

## Sample 4: queued, 219 characters, attempts 3

```
Windows to circle. Dec. 20, 1 p.m. ET on ESPN2: No. 3 Houston vs. Florida State, an early tip with a heavyweight. Dec. 19, 10 p.m. ET on USA Net: No. 24 BYU vs. San Diego State for the late shift. No line yet on either.
```

Why these:
- `373229`: Highest-ranked team in the remaining weekend finalists (AP No. 3 Houston), early Dec. 20 window on ESPN2.
- `376046`: Late Dec. 19 window on USA Net with AP No. 24 BYU, a different time slot from the Houston game.

![slate sample 4](slate-4.png)
![slate sample 4](slate-4-2.png)
![slate sample 4](slate-4-3.png)

Footnotes: `373229.game_date_local` = 2026-12-20; `373229.tipoff_local` = 2026-12-20T13:00:00; `373229.away_ap_rank` = 3; `376046.game_date_local` = 2026-12-19; `376046.tipoff_local` = 2026-12-19T22:00:00; `376046.away_ap_rank` = 24

Rejected draft: Two windows to circle. Dec. 20, 1 p.m. ET on ESPN2: No. 3 Houston vs. Florida State, an early tip with a heavyweight. Dec. 19, 10 p.m. ET on USA Net: No. 24 BYU vs. San Diego State for the late shift. No line yet on either.
- write numbers as digits, not 'Two'

Rejected draft: 2 windows to circle. Dec. 20, 1 p.m. ET on ESPN2: No. 3 Houston vs. Florida State, an early tip with a heavyweight. Dec. 19, 10 p.m. ET on USA Net: No. 24 BYU vs. San Diego State for the late shift. No line yet on either.
- the number '2' has no matching footnote

## Sample 5: queued, 236 characters, attempts 3

```
Plan around these windows. Dec. 18, 5:30 p.m. ET on FS1: No. 13 Indiana hosts Missouri, the day's top game on our slate. Dec. 19, 3:30 p.m. ET on ESPN2: Wake Forest vs. West Virginia, AP No. 22, also tops its day. No line yet on either.
```

Why these:
- `373183`: Day's top-ranked game on the slate (day_rank 1), Dec. 18 on FS1, Indiana at home, ranked No. 13.
- `373217`: Day's top-ranked game for Dec. 19 (day_rank 1), neutral site on ESPN2, West Virginia ranked No. 22.

![slate sample 5](slate-5.png)
![slate sample 5](slate-5-2.png)
![slate sample 5](slate-5-3.png)

Footnotes: `373183.game_date_local` = 2026-12-18; `373183.tipoff_local` = 2026-12-18T17:30:00; `373183.home_ap_rank` = 13; `373183.day_rank` = 1; `373217.game_date_local` = 2026-12-19; `373217.tipoff_local` = 2026-12-19T15:30:00; `373217.away_ap_rank` = 22; `373217.day_rank` = 1

Rejected draft: Two windows to plan around. Dec. 18, 5:30 p.m. ET on FS1: No. 13 Indiana hosts Missouri, the day's top game on our slate. Dec. 19, 3:30 p.m. ET on ESPN2: Wake Forest vs. West Virginia, AP No. 22, also tops its day. No line yet on either.
- write numbers as digits, not 'Two'

Rejected draft: 2 windows to plan around. Dec. 18, 5:30 p.m. ET on FS1: No. 13 Indiana hosts Missouri, the day's top game on our slate. Dec. 19, 3:30 p.m. ET on ESPN2: Wake Forest vs. West Virginia, AP No. 22, also tops its day. No line yet on either.
- the number '2' has no matching footnote

