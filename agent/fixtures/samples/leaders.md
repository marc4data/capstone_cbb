# leaders: 5 sample posts (FIXTURE, dry run, nothing queued)

## Sample 1: queued, 270 characters, attempts 1

```
Jake Hall of New Mexico leads scoring at 27.3 a game, with UCF's Dior Johnson right behind at 27. Johnson has played 11 games to Hall's 9. In assists, Michigan State's Jeremy Fears Jr. leads at 9 a game with 70.3% true shooting. TCU's Brock Harding, second, is at 55.9%.
```

Why these:
- `points_per_game:200860`: Scoring leader; table lets us compare against rank 2 Dior Johnson, who has played more games.
- `assists_per_game:2474`: Assists leader; table shows his efficiency far above rank 2 Brock Harding.

![leaders sample 1](leaders-1.png)

Footnotes: `points_per_game:200860.leader_rank` = 1; `points_per_game:200860.value` = 27.333; `points_per_game:342.value` = 27; `points_per_game:342.games` = 11; `points_per_game:200860.games` = 9; `assists_per_game:2474.leader_rank` = 1; `assists_per_game:2474.value` = 9; `assists_per_game:2474.ts_pct` = 0.703; `assists_per_game:5482.leader_rank` = 2; `assists_per_game:5482.ts_pct` = 0.559

## Sample 2: queued, 254 characters, attempts 1

```
Rebounds with a scoring twist: Binghamton's Demetrius Lilley leads at 13.9 a game, but UNC Wilmington's Patrick Wessler (12.3) scores 21.3 to Lilley's 9.4. In true shooting, Michigan's J.P. Estrella leads at 78.1%; Saint Louis' Kellen Thames is at 77.1%.
```

Why these:
- `rebounds_per_game:3549`: Rebounding leader; the table lets us compare his scoring with rank 3 Wessler.
- `rebounds_per_game:5710`: Rank 3 rebounder who scores far more than the leader.
- `true_shooting_pct:307`: True shooting leader.
- `true_shooting_pct:809`: Rank 3 in true shooting, close behind the leader.

![leaders sample 2](leaders-2.png)

Footnotes: `rebounds_per_game:3549.value` = 13.889; `rebounds_per_game:3549.leader_rank` = 1; `rebounds_per_game:5710.rpg` = 12.3; `rebounds_per_game:5710.ppg` = 21.3; `rebounds_per_game:3549.ppg` = 9.4; `true_shooting_pct:307.value` = 0.781; `true_shooting_pct:307.leader_rank` = 1; `true_shooting_pct:809.ts_pct` = 0.771

## Sample 3: queued, 204 characters, attempts 1

```
Threes made per game has a tie at the top: Georgia State's Jaden Jackson and NC State's Paul McNeil Jr. both sit at 4.1. The wrinkle is the clock. McNeil gets there in 33 minutes a game, Jackson needs 36.
```

Why these:
- `threes_made_per_game:1298`: Co-leader in threes made per game, tied at rank 1; plays more minutes than the other co-leader.
- `threes_made_per_game:2862`: Co-leader in threes made per game, tied at rank 1; reaches the same number in fewer minutes.

![leaders sample 3](leaders-3.png)

Footnotes: `threes_made_per_game:1298.leader_rank` = 1; `threes_made_per_game:1298.threes_pg` = 4.1; `threes_made_per_game:2862.threes_pg` = 4.1; `threes_made_per_game:2862.mpg` = 33; `threes_made_per_game:1298.mpg` = 36

## Sample 4: queued, 256 characters, attempts 1

```
Jake Hall of New Mexico leads scoring at 27.3 a game, but UCF's Dior Johnson is right behind at 27 over 11 games to Hall's 9. Austin Peay's Zyree Collins is at 26.6 while playing 40.9 minutes a night. The scoring race is tighter than the top spot suggests.
```

Why these:
- `points_per_game:200860`: Scoring leader; tight race with the next two
- `points_per_game:342`: Second at 27 points, with more games played than the leader
- `points_per_game:198112`: Third, with the heaviest minutes of the three

![leaders sample 4](leaders-4.png)

Footnotes: `points_per_game:200860.leader_rank` = 1; `points_per_game:200860.ppg` = 27.3; `points_per_game:342.ppg` = 27; `points_per_game:342.games` = 11; `points_per_game:200860.games` = 9; `points_per_game:198112.ppg` = 26.6; `points_per_game:198112.mpg` = 40.9

## Sample 5: queued, 252 characters, attempts 1

```
Jeremy Fears Jr. leads the assist chart at 9 a game for Michigan State, and he isn't paying for it with empty shooting. His 70.3% true shooting is well clear of the passers right behind him: TCU's Brock Harding at 55.9% and LSU's Donovan Dent at 49.9%.
```

Why these:
- `assists_per_game:2474`: Assist leader; least-used leader row among finalists, with a efficiency comparison vs. the next passers.
- `assists_per_game:5482`: Rank 2 assist man, comparison on true shooting.
- `assists_per_game:6436`: Rank 3 assist man, comparison on true shooting.

![leaders sample 5](leaders-5.png)

Footnotes: `assists_per_game:2474.leader_rank` = 1; `assists_per_game:2474.value` = 9; `assists_per_game:2474.ts_pct` = 0.703; `assists_per_game:5482.ts_pct` = 0.559; `assists_per_game:6436.ts_pct` = 0.499

