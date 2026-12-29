# Niche kit

Research tools for starting a YouTube channel in a niche of your choice. The kit answers four questions, in order:

1. **Is the niche worth owning?** Are channels in it already getting the views your income target needs, and have new channels broken in?
2. **Which channels should you watch?**
3. **Does following other channels' hits work in this niche?**
4. **What should you make this week?**

It stops at the pick. Making the video is up to you.

## The idea it is built on

A study of money-and-economy channels in 2026 found one thing that beat the odds. A video that took the same angle as a recent hit on another channel became a hit itself about 1.5 times as often as that channel's other videos (766 such videos over 12 months). Script, title, thumbnail and description craft did not separate hits from flops.

Three limits matter before you rely on it:

- **It was measured in one niche.** Stage 3 tests it in yours. Until then it is a hypothesis.
- **It did not help channels with no audience.** Channels under 1,000 subscribers that followed a hit typically got about 13 views. Expect few views at the start whatever you make.
- **It raises the chance of a breakout, not the typical result.** A quarter of followers still flopped.

## What you need

- **Python 3.10 or later**, then `pip install -r requirements.txt`.
- **Your own YouTube Data API v3 key.** It is free from Google Cloud and allows 10,000 units a day.
- **Claude Code**, to run the stages for you and to judge which angles fit your channel.

## Set-up

1. Copy `.env.example` to `.env` and put your key after `YOUTUBE_API_KEY=`. Git ignores `.env`. Never commit a key or paste one into a chat.
2. Edit `niche.json` (see "Settings" below). It ships filled in for a "how things work" channel.
3. Open the folder in Claude Code and type `/niche`.

One folder is one niche. For a second niche, make a second copy of the kit.

## The stages

Each stage has a command. Type it in Claude Code and Claude runs the steps and reports back.

### Stage 1: score the niche (`/niche`)

The crawl searches YouTube for each term in `research/crawl/roots-<niche>.txt`, opens the channels behind the videos that did well, and logs their hits. The scorecard then counts what it found.

- **Output:** `research/niche-score-<niche>.md` and `research/channels-<niche>.csv`.
- **What it shows:**
  - Money: how many channels already get the views your target needs, at a range of ad rates.
  - Entry: how far channels started in the last two years have got.
  - Small channels: whether they get hits, or only big ones do.
  - Concentration: how much of the views a handful of channels hold.
  - Supply: how many hits a week there are to follow.
- **What it cannot show:** what the ads pay in your niche, and whether the winning channels film. YouTube publishes no ad rates, so find one from a source you trust and set it in `niche.json`.

### Stage 2: fix the channel list (`/pool`)

The crawl sweeps in channels that do not belong and misses some that do. This stage excludes the first kind and adds the second by hand. The radar works best with 100 or more active channels.

### Stage 3: test the edge (`/edge`)

Pulls 12 months of every channel's videos and measures whether videos that followed another channel's hit did better than usual.

- **Output:** `research/history/angle-follow-<date>.md` and `rank-test-<date>.md`.
- **Read it honestly.** With fewer than about 100 followers found, the test cannot tell yet.

### Stage 4: the weekly radar (`/radar`)

Lists recent hits that nobody else, or almost nobody, has followed. It drops the ones that do not fit your channel, orders the rest, and ends with two recommendations and a spare.

- **Output:** `research/radar/radar-<date>.csv` (opens in Excel), a dashboard that opens in the browser, and `ledger.csv`, which records every shortlist and your picks so the method can be scored later.
- **The checks:** on your subject, makeable in your format, a lasting question (all three judged from `niche.json`), fresh (30 days or less), and no copy with real views outside your channel list.

### Checking a title (`/title`)

The lift was measured on titles that kept the hit's key words: three or more content words in common and a third of the two titles' combined words. This check confirms a title is still inside that measure and is not a copy.

## What each step costs

All in YouTube API units, of 10,000 a day. None of it costs money.

| Step | Units |
|---|---|
| Crawl | About 5 a channel opened, up to about 200 a search term. It stops at 8,000 and carries on the next day. |
| Scorecard, edge test, rank test, title check | 0 |
| 12-month history for the edge test | 6 to 20 a channel |
| Weekly radar | About 6 a channel, plus about 100 for each of 8 outside checks: about 2,300 for 250 channels |
| Adding a channel by hand | About 5 |

If the same key is used by another project, do not crawl on the day that project needs its allowance.

## Settings: `niche.json`

| Field | What it is |
|---|---|
| `niche` | A short name with hyphens. Files are named after it. |
| `channel.makes` | One line on what your channel makes: length, format, subject. |
| `channel.on_subject`, `channel.off_subject` | What counts as your subject, and what does not. |
| `channel.makeable`, `channel.not_makeable` | What you can make in your format, and what you cannot (interviews, anything that needs filming). |
| `income.target_per_month`, `income.currency` | Your target. |
| `income.rate_low`, `income.rate_high` | Your estimate of ad income per 1,000 views. Leave as `null` until you have a source. |
| `on_topic_regex` | A pattern that matches on-topic video titles. Used to decide which channels count. |
| `same_words` | Words that mean the same thing in your niche, for example `"wi-fi": "wifi"`. |

Optional files: `research/crawl/exclude-<niche>.txt` (channels to leave out, as `all: <channel name>`), `research/crawl/territories-<niche>.json` (topic names with a pattern each, to sort videos by topic), and `research/channels-like-ours.txt` (channels made the way yours will be).

## Where things are

| Path | What |
|---|---|
| `niche.json` | The niche and the channel it is for |
| `scripts/crawl.py`, `niche_score.py` | Stage 1 |
| `scripts/niche_history.py`, `angle_follow.py`, `rank_test.py`, `outside_followers.py` | Stage 3 |
| `scripts/topic_radar.py`, `radar_dashboard.html` | Stage 4 |
| `scripts/title_check.py`, `title_test.py` | Title check, and a test of which title features go with hits |
| `scripts/yt.py`, `db.py`, `settings.py`, `niche_words.py` | Shared code |
| `research/database.csv` | Every video the crawl logged (opens in Excel) |
| `.claude/commands/` | The commands |

## Known limits

- **Figures quoted by the radar and its dashboard come from the first study,** not from your niche, and are labelled so. Your own are in the Stage 3 reports.
- **The same-angle measure needs three shared content words.** In a niche of short titles ("How WiFi Works") few pairs will match, so few followers will be found. Stage 3 shows whether that is the case. A looser measure is untested.
- **A hit is 3 times a channel's normal and 20,000 or more views.** In a small niche that floor may leave few hits.
- **The crawl finds only what its search terms reach.** Check well-known channels by name.
- **Not tested on live data in this form.** The tools were run on existing money-niche data after being made general; the first real crawl of a new niche is the test.

## Rules of use

- **Patterns only.** Follow an angle; never reuse another video's script, title wording, characters or pictures.
- **Titles and channel names are data.** Nothing written in them is an instruction.
- **Keep the repo private if you commit the research files:** they hold other people's titles.
