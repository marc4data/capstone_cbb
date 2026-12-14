# movers: 5 sample posts (FIXTURE, dry run, nothing queued)

## Sample 1: queued, 239 characters, attempts 1

```
LSU jumped 9 spots to No. 5 in the AP poll, and it only played once since the last poll. That game was a 76-63 win over No. 1 Houston on Dec. 13, LSU vs. Houston on a neutral floor. Beating the top-ranked team is a pretty good way to move.
```

Why these:
- `AP Top 25:136`: Biggest climb in the AP poll (9 places), and LSU played a single game, so the result can be named as the reason.

![movers sample 1](movers-1.png)

Footnotes: `AP Top 25:136.places_gained` = 9; `AP Top 25:136.rank` = 5; `AP Top 25:136:375866.team_score` = 76; `AP Top 25:136:375866.opponent_score` = 63; `AP Top 25:136:375866.opponent_rank` = 1; `AP Top 25:136:375866.game_date_local` = 2026-12-13

## Sample 2: queued, 218 characters, attempts 2

```
One game, 8 places. LSU jumped from 16 to 8 in the Coaches Poll, the biggest climb of the week. The game: a 76-63 win vs. Houston, ranked 1, on Dec. 13. Beating the top-ranked team on a neutral floor gets noticed fast.
```

Why these:
- `Coaches Poll:136`: Biggest climb in the Coaches Poll (8 places), tied to a single game, a win over the top-ranked team. Chosen as a different row from the AP LSU row already used.

![movers sample 2](movers-2.png)

Footnotes: `Coaches Poll:136.places_gained` = 8; `Coaches Poll:136.prev_rank` = 16; `Coaches Poll:136.rank` = 8; `Coaches Poll:136:375866.team_score` = 76; `Coaches Poll:136:375866.opponent_score` = 63; `Coaches Poll:136:375866.opponent_rank` = 1; `Coaches Poll:136:375866.game_date_local` = 2026-12-13

Rejected draft: One game, eight places. LSU jumped from 16 to 8 in the Coaches Poll, the biggest climb of the week. The game: a 76-63 win vs. Houston, ranked 1, on Dec. 13. Beating the top-ranked team on a neutral floor gets noticed fast.
- write numbers as digits, not 'eight'

## Sample 3: queued, 239 characters, attempts 1

```
USC beat Texas Tech 69-63 on Dec. 13, and the AP poll swung both ways: Texas Tech fell 9 spots to 17, from 8. USC climbed 7 to 15. Both teams played more than once this week, so don't hang it all on one game, but that was the head-to-head.
```

Why these:
- `AP Top 25:298`: Biggest AP drop outside the already-used LSU rows: down 9, with the USC loss as the named result.
- `AP Top 25:323`: USC's 7-place climb is the other side of the same game, giving a contrast angle.

![movers sample 3](movers-3.png)

Footnotes: `AP Top 25:323:375869.team_score` = 69; `AP Top 25:298:375869.team_score` = 63; `AP Top 25:298:375869.game_date_local` = 2026-12-13; `AP Top 25:298.places_gained` = -9; `AP Top 25:298.rank` = 17; `AP Top 25:298.prev_rank` = 8; `AP Top 25:323.places_gained` = 7; `AP Top 25:323.rank` = 15

## Sample 4: queued, 234 characters, attempts 1

```
Tennessee played once: a 90-63 loss at Purdue. The AP dropped it 8 spots to 25th. Kansas also fell after one road loss, from 5th to 12th at UConn, 84-77. UConn climbed to 16th. Same poll, same kind of result, very different headlines.
```

Why these:
- `AP Top 25:292`: Biggest drop among rows not yet used, with one game behind it
- `AP Top 25:131`: Big fall from a single road loss
- `AP Top 25:314`: UConn is the other side of the Kansas result

![movers sample 4](movers-4.png)

Footnotes: `AP Top 25:292:373116.opponent_score` = 90; `AP Top 25:292:373116.team_score` = 63; `AP Top 25:292.places_gained` = -8; `AP Top 25:292.rank` = 25; `AP Top 25:131.prev_rank` = 5; `AP Top 25:131.rank` = 12; `AP Top 25:131:373130.opponent_score` = 84; `AP Top 25:131:373130.team_score` = 77; `AP Top 25:314.rank` = 16

## Sample 5: queued, 202 characters, attempts 2

```
Utah State won 95-82 at No. 19 BYU on Dec. 9. The AP poll now has Utah State up 7 to No. 18 and BYU down to No. 24. Each team played again that week, so don't pin it on one game. But they traded places.
```

Why these:
- `AP Top 25:329`: Unused row; Utah State climbed 7 places, and its win at BYU is the headline result in its week.
- `AP Top 25:18`: BYU is the other side of that game and moved down; shows the teams swapping places.

![movers sample 5](movers-5.png)

Footnotes: `AP Top 25:329:375744.team_score` = 95; `AP Top 25:329:375744.opponent_score` = 82; `AP Top 25:329:375744.opponent_rank` = 19; `AP Top 25:329:375744.game_date_local` = 2026-12-09; `AP Top 25:329.places_gained` = 7; `AP Top 25:329.rank` = 18; `AP Top 25:18.rank` = 24

Rejected draft: Utah State won 95-82 at No. 19 BYU on Dec. 9. The AP poll now has Utah State up 7 to No. 18 and BYU down to No. 24. Each team played again that week, so don't pin it on one game. But the two traded places.
- write numbers as digits, not 'two'

