# movers: 5 sample posts (FIXTURE, dry run, nothing queued)

## Sample 1: queued, 185 characters, attempts 1

```
Dec. 7 poll shakeup: Louisville tumbled from 7 to 18 in the AP, and to 19 in the Coaches Poll. Virginia slid from 2 to 11 in the AP. St. John's went the other way, jumping from 15 to 7.
```

Why these:
- `AP Top 25:150`: Louisville's 11-place fall from 7 to 18 in the AP is the biggest drop in the series.
- `Coaches Poll:150`: Louisville also fell in the Coaches Poll, showing both polls agree.
- `AP Top 25:339`: Virginia fell from 2 to 11, a 9-place drop.
- `AP Top 25:279`: St. John's 8-place climb is the biggest rise, a counterpoint to the drops.

Footnotes: `AP Top 25:150.poll_date` = 2026-12-07; `AP Top 25:150.prev_rank` = 7; `AP Top 25:150.rank` = 18; `Coaches Poll:150.rank` = 19; `AP Top 25:339.prev_rank` = 2; `AP Top 25:339.rank` = 11; `AP Top 25:279.prev_rank` = 15; `AP Top 25:279.rank` = 7

## Sample 2: queued, 169 characters, attempts 1

```
Climbers near the top of the latest AP poll: Duke went from 13 to 6, Kansas from 10 to 5, and Michigan State from 8 to 4. Duke's 7-spot leap was the biggest of the trio.
```

Why these:
- `AP Top 25:72`: Duke's climb was the biggest among the three top-of-poll risers chosen.
- `AP Top 25:131`: Kansas moved into the top five.
- `AP Top 25:169`: Michigan State moved up to the number 4 spot.

Footnotes: `AP Top 25:72.prev_rank` = 13; `AP Top 25:72.rank` = 6; `AP Top 25:131.prev_rank` = 10; `AP Top 25:131.rank` = 5; `AP Top 25:169.prev_rank` = 8; `AP Top 25:169.rank` = 4; `AP Top 25:72.places_gained` = 7

## Sample 3: queued, 179 characters, attempts 1

```
Coaches Poll, Dec. 7: Virginia went from No. 2 to No. 10 in one week. Duke (13 to 8) and St. John's (14 to 9) each climbed 5 spots and now sit right above the Cavaliers' new spot.
```

Why these:
- `Coaches Poll:339`: Biggest-name fall: Virginia dropped from No. 2 to No. 10 in the Coaches Poll, a row not yet used.
- `Coaches Poll:72`: Duke climbed 5 spots to No. 8 in the Coaches Poll.
- `Coaches Poll:279`: St. John's also climbed 5 spots to No. 9 in the Coaches Poll.

Footnotes: `Coaches Poll:339.poll_date` = 2026-12-07; `Coaches Poll:339.prev_rank` = 2; `Coaches Poll:339.rank` = 10; `Coaches Poll:72.prev_rank` = 13; `Coaches Poll:72.rank` = 8; `Coaches Poll:72.places_gained` = 5; `Coaches Poll:279.prev_rank` = 14; `Coaches Poll:279.rank` = 9; `Coaches Poll:279.places_gained` = 5

## Sample 4: queued, 197 characters, attempts 1

```
Coaches Poll, Dec. 7: Indiana climbs 5 spots, from 19 to 14. Miami makes the same 5-place jump, 20 to 15. Arizona goes the other way: down from 6 to 12 with the coaches, and from 6 to 13 in the AP.
```

Why these:
- `Coaches Poll:121`: Indiana's 5-place climb in the Coaches Poll
- `Coaches Poll:168`: Miami's matching 5-place climb
- `Coaches Poll:11`: Arizona's big drop in the Coaches Poll
- `AP Top 25:11`: Arizona's even bigger drop in the AP poll

Footnotes: `Coaches Poll:121.poll_date` = 2026-12-07; `Coaches Poll:121.places_gained` = 5; `Coaches Poll:121.prev_rank` = 19; `Coaches Poll:121.rank` = 14; `Coaches Poll:168.places_gained` = 5; `Coaches Poll:168.prev_rank` = 20; `Coaches Poll:168.rank` = 15; `Coaches Poll:11.prev_rank` = 6; `Coaches Poll:11.rank` = 12; `AP Top 25:11.prev_rank` = 6; `AP Top 25:11.rank` = 13

## Sample 5: queued, 199 characters, attempts 1

```
Slide watch in the latest polls: Florida was No. 3 in the AP Top 25 last week and is now No. 9. Tennessee dropped in both polls, from 11th to 17th in the AP and from 12th to 17th in the Coaches Poll.
```

Why these:
- `AP Top 25:87`: Biggest AP fall among unused rows: Florida from 3rd to 9th.
- `AP Top 25:292`: Tennessee fell in the AP, 11th to 17th.
- `Coaches Poll:292`: Tennessee also fell in the Coaches Poll, 12th to 17th, so the slide shows in both polls.

Footnotes: `AP Top 25:87.prev_rank` = 3; `AP Top 25:87.rank` = 9; `AP Top 25:292.prev_rank` = 11; `AP Top 25:292.rank` = 17; `Coaches Poll:292.prev_rank` = 12; `Coaches Poll:292.rank` = 17

