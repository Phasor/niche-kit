---
description: Test whether following other channels' hits works in this niche
---
Run the edge test for the niche in `niche.json`. Read `README.md` ("Stage 3") first.

1. Say what the history pull will use: about 6 to 20 API units a channel for 12 months, so 2,000 to 5,000 units for 250 channels. Start when the user agrees:
   `python scripts/niche_history.py --days 365 --uploads 500 --name year-history`
2. Run `python scripts/angle_follow.py research/history/year-history-<date>.csv`, then `python scripts/rank_test.py research/history/year-history-<date>.csv`. Neither uses the API.
3. Read both reports in full. Report to the user:
   - how many followers were found. Under about 100, say plainly that the test cannot tell yet;
   - the lift for videos that followed a hit, against the placebo (videos that came before a hit);
   - whether fresher hits or open angles did better, and how sure that is;
   - the comparison with the first study (1.54 times over 12 months in money and the economy).
4. If few followers were found, look at why. Titles in this niche may be too short for the same-angle measure (3 or more shared content words). Say so; do not loosen the measure without the user's decision, because a looser measure is untested.
5. Give a plain verdict: the edge shows here, does not show, or cannot be told yet.
$ARGUMENTS
