# leaders: 5 sample posts (FIXTURE, dry run, nothing queued)

## Sample 1: queued, 269 characters, attempts 2

```
The scoring chart is a tight squeeze. New Mexico's Jake Hall leads at 27.3 points per game through 9 games. UCF's Dior Johnson is at 27, and Austin Peay's Zyree Collins is at 26.6.

Assists: Michigan State's Jeremy Fears Jr. averages 9, with TCU's Brock Harding at 8.8.
```

Why these:
- `points_per_game:200860`: Scoring leader, with only a sliver separating the top players.
- `points_per_game:342`: Second in scoring, just behind the leader.
- `points_per_game:198112`: Third in scoring, in fewer games.
- `assists_per_game:2474`: Assist leader at 9 per game.
- `assists_per_game:5482`: Close second in assists.

Footnotes: `points_per_game:200860.leader_rank` = 1; `points_per_game:200860.value` = 27.333; `points_per_game:200860.games` = 9; `points_per_game:342.value` = 27; `points_per_game:198112.value` = 26.571; `assists_per_game:2474.value` = 9; `assists_per_game:5482.value` = 8.818

Rejected draft: The scoring chart is a three-way squeeze. New Mexico's Jake Hall leads at 27.3 points per game through 9 games. UCF's Dior Johnson is at 27, and Austin Peay's Zyree Collins is at 26.6. /  / Assists are just as tight: Michigan State's Jeremy Fears Jr. averages 9, with TCU's Brock Harding at 8.8.
- the post is 291 characters, over the limit of 280
- write numbers as digits, not 'three'

## Sample 2: queued, 239 characters, attempts 2

```
Snipers share the top spot on the threes board: Georgia State's Jaden Jackson and NC State's Paul McNeil Jr. lead at 4.1 made per game. Creighton's Wes Enis is close behind at 3.9. And Michigan's J.P. Estrella leads true shooting at 78.1%.
```

Why these:
- `threes_made_per_game:1298`: Co-leader in threes made per game
- `threes_made_per_game:2862`: Co-leader, tied at the same value
- `threes_made_per_game:202225`: Close behind the leaders
- `true_shooting_pct:307`: Leads the country in true shooting, a different angle from scoring and assists

Footnotes: `threes_made_per_game:1298.leader_rank` = 1; `threes_made_per_game:1298.value` = 4.091; `threes_made_per_game:2862.leader_rank` = 1; `threes_made_per_game:2862.value` = 4.091; `threes_made_per_game:202225.value` = 3.909; `true_shooting_pct:307.leader_rank` = 1; `true_shooting_pct:307.value` = 0.781

Rejected draft: Two snipers, one spot atop the threes board: Georgia State's Jaden Jackson and NC State's Paul McNeil Jr. share the lead at 4.1 made per game. Creighton's Wes Enis is close behind at 3.9. And Michigan's J.P. Estrella leads true shooting at 78.1%.
- write numbers as digits, not 'Two'

## Sample 3: queued, 257 characters, attempts 1

```
Binghamton's Demetrius Lilley leads the nation with 13.9 rebounds a game. Portland State's Jaquay Randolph is at 12.4, UNC Wilmington's Patrick Wessler 12.3.

Utah State's Dallin Hall (77.7%) and Saint Louis's Kellen Thames (77.1%) are 2-3 in true shooting.
```

Why these:
- `rebounds_per_game:3549`: Rebounding leader, a fresh row not used in earlier samples
- `rebounds_per_game:216313`: Rank 2 rebounder for context
- `rebounds_per_game:5710`: Rank 3 rebounder for context
- `true_shooting_pct:7686`: Unused efficiency row, rank 2
- `true_shooting_pct:809`: Unused efficiency row, rank 3

Footnotes: `rebounds_per_game:3549.leader_rank` = 1; `rebounds_per_game:3549.value` = 13.889; `rebounds_per_game:216313.value` = 12.444; `rebounds_per_game:5710.value` = 12.3; `true_shooting_pct:7686.value` = 0.777; `true_shooting_pct:809.value` = 0.771; `true_shooting_pct:7686.leader_rank` = 2; `true_shooting_pct:809.leader_rank` = 3

## Sample 4: queued, 228 characters, attempts 2

```
The assists race is tight. Michigan State's Jeremy Fears Jr. leads at 9 per game, TCU's Brock Harding is next at 8.8, and LSU's Donovan Dent is right behind at 8.5. All of them have played 11 games, so it's a like-for-like race.
```

Why these:
- `assists_per_game:6436`: Only unused finalist row; Dent is in a tight assists race.
- `assists_per_game:2474`: Assists leader, gives the race context for Dent.
- `assists_per_game:5482`: Second in assists, sits between Fears and Dent.

Footnotes: `assists_per_game:2474.leader_rank` = 1; `assists_per_game:2474.value` = 9; `assists_per_game:5482.value` = 8.818; `assists_per_game:6436.value` = 8.455; `assists_per_game:6436.games` = 11

Rejected draft: The assists race is tight. Michigan State's Jeremy Fears Jr. leads at 9 per game, TCU's Brock Harding is next at 8.8, and LSU's Donovan Dent is third at 8.5. All three have played 11 games, so it's a like-for-like race.
- write numbers as digits, not 'three'

## Sample 5: queued, 255 characters, attempts 2

```
The scoring race is a squeeze. New Mexico's Jake Hall leads at 27.3 a game through 9 games. UCF's Dior Johnson is at 27 through 11. Austin Peay's Zyree Collins is at 26.6 through 7.

On the glass, Binghamton's Demetrius Lilley leads at 13.9 boards a game.
```

Why these:
- `points_per_game:200860`: Scoring leader; tight race with the next two scorers, with very different game counts.
- `points_per_game:342`: Rank 2 scorer, 11 games, close behind the leader.
- `points_per_game:198112`: Rank 3 scorer in only 7 games.
- `rebounds_per_game:3549`: Rebounding leader who has played 9 of his team's 10 games.

Footnotes: `points_per_game:200860.value` = 27.333; `points_per_game:200860.games` = 9; `points_per_game:200860.leader_rank` = 1; `points_per_game:342.value` = 27; `points_per_game:342.games` = 11; `points_per_game:198112.value` = 26.571; `points_per_game:198112.games` = 7; `rebounds_per_game:3549.value` = 13.889; `rebounds_per_game:3549.leader_rank` = 1

Rejected draft: The scoring race is a squeeze. New Mexico's Jake Hall leads at 27.3 a game through 9 games. UCF's Dior Johnson is at 27 through 11. Austin Peay's Zyree Collins is at 26.6 through just 7. /  / On the glass, Binghamton's Demetrius Lilley leads at 13.9 boards, and he has played 9 of 10 team games.
- the post is 291 characters, over the limit of 280

