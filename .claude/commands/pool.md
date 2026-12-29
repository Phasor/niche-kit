---
description: Review and fix the list of channels the radar will watch
---
Review the channel pool for the niche in `niche.json`. Read `README.md` ("Stage 2") first.

1. Open `research/channels-<niche>.csv` (run `python scripts/niche_score.py` if it is missing or old).
2. Show the user the on-topic channels by recent views, and separately the largest channels marked off-topic, so mistakes either way are visible.
3. Ask which well-known channels in the niche are missing. Add each with `python scripts/crawl.py --add <channel id or link>` (about 5 API units each). A missing name is common: the crawl only finds what its search terms reach.
4. Put channels that do not belong in `research/crawl/exclude-<niche>.txt` as `all: <channel name>`, with the user's agreement.
5. If the user knows which channels are made the way theirs will be (no filming, same format), list those names in `research/channels-like-ours.txt`, one a line. The radar marks their hits "made like ours".
6. Run the score again and report the pool's size: the radar works best with 100 or more active channels.
$ARGUMENTS
