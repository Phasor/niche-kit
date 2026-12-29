"""What do channels we do NOT track get when they follow a hit? The base rate behind the topic radar.

Usage:  python scripts/outside_followers.py [--hits 25] [--seed 7] [--history research/history/youtube-history-<date>.csv]
        python scripts/outside_followers.py --reuse research/history/outside-followers-<date>.csv     (rebuild the report, no search)
Output: research/history/outside-followers-<date>.md and .csv (one row a follower)

The proven-angle test (scripts/angle_follow.py) measures followers inside our channel pool, and a channel is only in
the pool because the crawl once found a video of its that did well. This script looks outside it: for a random
sample of on-subject hits 21 to 75 days old, it searches YouTube for long videos with the same angle published
after the hit by channels not in the pool, and records what they got and how big each channel is.

  hit        3x the channel's normal and 20,000+ views (as in scripts/topic_radar.py); its topic must be sorted.
  follower   same angle by the radar's title-word measure, 4 minutes or longer, published after the hit, channel
             not in the pool. "Late" = 7 or more days after the hit, the window the proven-angle test used.
  search     one YouTube search a hit, 50 results by relevance, so it sees what search surfaces: the smallest
             copies are under-counted, which makes the figures kinder than the truth.
  own normal for followers from channels under 10,000 subscribers, the channel's last 40 uploads are read and the
             follower is compared with that channel's other long videos (yt.score), as in the proven-angle test.
About 102 API units a hit, plus 2 a small channel.
"""
import argparse
import csv
import datetime as dt
import random
import re
import statistics

import yt
from angle_follow import STOP
from topic_radar import load, newest_history, same_angle, toks


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hits", type=int, default=25)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--history")
    ap.add_argument("--reuse", help="a csv this script wrote earlier: skip the search and rebuild the report from it")
    a = ap.parse_args()
    today = dt.date.today()
    path = yt.ROOT / a.history if a.history else newest_history()
    H = load(path, today)
    pool = {r["channel_id"] for r in H}
    cand = sorted((r for r in H if r["b"] and 21 <= r["age"] <= 75 and r["topic"] != "unsorted"), key=lambda r: r["video_id"])
    random.Random(a.seed).shuffle(cand)
    rows, done = [], []
    if a.reuse:
        rows = list(csv.DictReader(open(yt.ROOT / a.reuse, encoding="utf-8-sig")))
        for r in rows:
            for k in ("hit_views", "views", "days_after", "days_old", "minutes", "subs"):
                r[k] = int(r[k])
            r["overlap"] = float(r["overlap"])
        by = {h["video_id"]: h for h in H}
        done = [by[i] for i in dict.fromkeys(r["hit_id"] for r in rows) if i in by]
    for h in ([] if a.reuse else cand[:a.hits]):
        words = [w for w in re.findall(r"[A-Za-z0-9$£%']+", h["title"]) if w.lower().replace("'", "") not in STOP][:8]
        try:
            r = yt.call("search", part="snippet", type="video", q=" ".join(words), maxResults=50, order="relevance", publishedAfter=h["published"][:10] + "T00:00:00Z")
        except RuntimeError as e:
            print(f"stopped after {len(done)} hits: {e}")
            break
        done.append(h)
        ids = [it["id"]["videoId"] for it in r.get("items", []) if it["snippet"]["channelId"] not in pool]
        for v in (yt.videos(ids) if ids else []):
            d = dt.date.fromisoformat(v["published"])
            if v["seconds"] >= 240 and d > h["d"] and same_angle(toks(v["title"]), h["tok"]):
                t = toks(v["title"])
                rows.append({"hit_id": h["video_id"], "hit": h["title"], "hit_channel": h["channel"], "hit_views": h["v"], "hit_published": h["d"].isoformat(),
                             "video_id": v["id"], "title": v["title"], "channel": v["channel"], "channel_id": v["channel_id"], "views": v["views"],
                             "published": v["published"], "days_after": (d - h["d"]).days, "days_old": (today - d).days, "minutes": round(v["seconds"] / 60),
                             "overlap": round(len(t & h["tok"]) / len(t | h["tok"]), 2)})
    chans = sorted({r["channel_id"] for r in rows})
    info = {}
    for i in range(0, 0 if a.reuse else len(chans), 50):
        for c in yt.call("channels", part="statistics,snippet", id=",".join(chans[i:i + 50])).get("items", []):
            info[c["id"]] = (int(c["statistics"].get("subscriberCount", 0)), c["snippet"]["publishedAt"][:10])
    for r in rows:
        if not a.reuse:
            r["subs"], r["channel_started"] = info.get(r["channel_id"], (0, ""))
    out = yt.ROOT / "research" / "history"
    if rows and not a.reuse:
        with (out / f"outside-followers-{today}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    def line(name: str, g: list) -> str:
        if not g:
            return f"| {name} | 0 | | | | | |"
        v = sorted(r["views"] for r in g)
        return (f"| {name} | {len(g)} | {int(statistics.median(v)):,} | {v[int(len(v) * 0.9) - 1 if len(v) >= 10 else -1]:,} | "
                f"{sum(x >= 1000 for x in v) / len(v):.0%} | {sum(x >= 10_000 for x in v) / len(v):.0%} | {sum(x >= 100_000 for x in v) / len(v):.0%} |")

    old = [r for r in rows if r["days_old"] >= 7]      # give each follower a week to collect views
    head = ["| | Followers | Median views | 9 in 10 got under | Reached 1,000 | Reached 10,000 | Reached 100,000 |", "|---|---|---|---|---|---|---|"]
    L = [f"# What channels outside our pool got when they followed a hit ({today})", "",
         f"{len(done)} hits sampled at random (seed {a.seed}) from on-subject hits 21 to 75 days old in `{path.name}`; {sum(1 for h in done if any(r['hit_id'] == h['video_id'] for r in rows))} of them had at least one outside follower. "
         f"{len(rows)} outside followers found, {len(old)} of them a week old or more (the rest are left out below). Method and limits in scripts/outside_followers.py.", "",
         "## By the size of the following channel", ""] + head
    for name, lo, hi in (("under 1,000 subscribers", 0, 1000), ("1,000 to 10,000", 1000, 10_000), ("10,000 to 100,000", 10_000, 100_000), ("100,000 or more", 100_000, 10 ** 12)):
        L.append(line(name, [r for r in old if lo <= r["subs"] < hi]))
    L.append(line("all", old))
    L += ["", "## Channels under 10,000 subscribers, cut other ways", ""] + head
    sm = [r for r in old if r["subs"] < 10_000]
    for name, g in (("followed 7 or more days after the hit", [r for r in sm if r["days_after"] >= 7]), ("followed within 6 days", [r for r in sm if r["days_after"] < 7]),
                    ("near copy of the title (overlap 0.6+)", [r for r in sm if r["overlap"] >= 0.6]), ("reworded title", [r for r in sm if r["overlap"] < 0.6]),
                    ("8 minutes or longer", [r for r in sm if r["minutes"] >= 8]), ("under 8 minutes", [r for r in sm if r["minutes"] < 8]),
                    ("channel started in the last 6 months", [r for r in sm if r["channel_started"] >= (today - dt.timedelta(days=183)).isoformat()]),
                    ("channel older than that", [r for r in sm if r["channel_started"] and r["channel_started"] < (today - dt.timedelta(days=183)).isoformat()])):
        L.append(line(name, g))
    ups = {}
    for r in sm:      # each small follower against its own channel's other long videos
        if r["channel_id"] not in ups:
            try:
                ups[r["channel_id"]] = [v for v in yt.score(yt.uploads("UU" + r["channel_id"][2:], 40)) if v["seconds"] >= 240]
            except RuntimeError:
                ups[r["channel_id"]] = []
        mine = next((v for v in ups[r["channel_id"]] if v["id"] == r["video_id"]), None)
        rest = [v for v in ups[r["channel_id"]] if v["id"] != r["video_id"]]
        r["_m"], r["_n"] = (mine["mult"] if mine else None), len(rest)
        r["_e"] = sum(v["mult"] >= 3 for v in rest) / len(rest) if rest else None
        r["_med"] = statistics.median(v["views"] for v in rest) if rest else None
    L += ["", "## Against their own normal (channels under 10,000 subscribers with 5 or more other long videos)", "",
          "| | Followers | Reached 3x their own normal | Expected from their other videos | Lift | Median views | Median of their other videos |", "|---|---|---|---|---|---|---|"]
    for name, g in (("under 1,000 subscribers", [r for r in sm if r["subs"] < 1000]), ("1,000 to 10,000", [r for r in sm if r["subs"] >= 1000]), ("all under 10,000", sm)):
        g = [r for r in g if r["_m"] is not None and r["_n"] >= 5]
        if g:
            n, e = sum(r["_m"] >= 3 for r in g), sum(r["_e"] for r in g)
            L.append(f"| {name} | {len(g)} | {n} | {e:.1f} | {n / e:.2f} | {int(statistics.median(r['views'] for r in g)):,} | {int(statistics.median(r['_med'] for r in g)):,} |" if e else f"| {name} | {len(g)} | {n} | 0 | | | |")
    fresh = [r for r in sm if r["_n"] < 5]
    if fresh:
        L += ["", f"Channels with fewer than 5 other long videos (near enough new): {len(fresh)} followers, median {int(statistics.median(r['views'] for r in fresh)):,} views, {sum(r['views'] >= 1000 for r in fresh)} reached 1,000."]
    L += ["", "For a channel this small, 3x its own normal can still be under 100 views: read the lift beside the view counts."]
    L += ["", "## The best outside followers from channels under 10,000 subscribers", "", "| Follower | Channel | Subscribers | Views | Days after the hit | The hit |", "|---|---|---|---|---|---|"]
    for r in sorted(sm, key=lambda r: -r["views"])[:15]:
        L.append(f"| [{r['title'][:70].replace('|', '/')}](https://www.youtube.com/watch?v={r['video_id']}) | {r['channel'][:24]} | {yt.fmt(r['subs'])} | {yt.fmt(r['views'])} | {r['days_after']} | {r['hit'][:50].replace('|', '/')} ({r['hit_channel'][:18]}, {yt.fmt(r['hit_views'])}) |")
    L += ["", "## The hits sampled", "", "| Hit | Channel | Views | Outside followers found |", "|---|---|---|---|"]
    for h in done:
        L.append(f"| {h['title'][:80].replace('|', '/')} | {h['channel'][:24]} | {yt.fmt(h['v'])} | {sum(1 for r in rows if r['hit_id'] == h['video_id'])} |")
    L += ["", "## Limits", "", "- One search a hit, 50 results by relevance: the smallest copies are under-counted.",
          "- Nothing here says why the small channels' videos got so little: the channel's size and the video's quality cannot be separated, and nothing was watched.",
          "- Small samples, one niche, one date. Angles are matched by title words."]
    (out / f"outside-followers-{today}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    cut = next(i for i, x in enumerate(L) if x.startswith("## The hits sampled"))
    print("\n".join(L[:cut]))
    print(f"about {yt.used} API units")


if __name__ == "__main__":
    main()
