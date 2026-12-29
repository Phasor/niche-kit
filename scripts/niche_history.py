"""Niche history: every long video our niche's channels published in the last N days, scored against its channel.

Usage:  python scripts/niche_history.py [--days 100] [--max-channels 250] [--uploads 120] [--name youtube-history]
Output: research/history/<name>-<date>.csv   (the radar reads the newest youtube-history file; give a long pull another name,
        e.g. --days 365 --uploads 500 --name year-history, about 6 to 20 API units a channel)

The outcome side of every backtest and the input to scripts/topic_radar.py.
  pool        channels the niche's crawl opened (research/crawl/<niche>-state.json, the niche named in niche.json) that uploaded in the
              last 90 days, minus the hand exclusions, most-viewed first, up to --max-channels.
  multiple    views divided by the median of the channel's neighbouring uploads (yt.score), so a growing
              channel is compared with itself at the time.
  win         multiple of 1.5 or more and at least 20,000 views. Videos under 7 days old are still collecting
              views; they are kept but flagged young.
A channel that uploads many times a day may have fewer than --days days inside its last --uploads uploads.
About 6 API units a channel at the default --uploads.
"""
import argparse
import csv
import datetime as dt
import json
import re

import yt
from niche_words import HOME, latin


def build(days: int = 100, max_channels: int = 250, uploads: int = 120, name: str = "youtube-history"):
    """Fetch the history and write today's file. Returns its path."""
    a = argparse.Namespace(days=days, max_channels=max_channels, uploads=uploads)
    crawl = yt.ROOT / "research" / "crawl"
    sp = crawl / f"{HOME}-state.json"
    if not sp.exists():
        raise SystemExit(f"{sp} is missing: crawl the niche first (python scripts/crawl.py).")
    state = json.loads(sp.read_text(encoding="utf-8"))["channels"]
    _, out_names = yt.excluded(HOME)
    home = sorted(((c["views90"], cid, c) for cid, c in state.items()
                   if "skipped" not in c and c.get("n90") and c["title"].strip() not in out_names), key=lambda t: -t[0])
    tp = crawl / f"territories-{HOME}.json"     # optional: [["topic name", "regex"], ...]; a rule named "off-topic" drops the video
    rules = [(n, re.compile(rx, re.I)) for n, rx in json.loads(tp.read_text(encoding="utf-8"))] if tp.exists() else []
    today = dt.date.today()
    cut = (today - dt.timedelta(days=a.days)).isoformat()
    rows = []
    for _, cid, c in home[:a.max_channels]:
        try:
            scored = yt.score(yt.uploads("UU" + cid[2:], a.uploads))
        except RuntimeError as e:
            if "quota" in str(e).lower():       # the day's API allowance is spent: stop, and say the file is partial
                print(f"  STOPPED at {c['title']}: the API allowance ran out. The file below is partial.")
                break
            print(f"  skipped {c['title']}: {e}")
            continue
        for v in scored:
            if v["published"] < cut or not latin(v["title"]):
                continue
            ch = c["title"].strip()
            topic = next((n for n, rx in rules if rx.search(f"{ch} | {v['title']}" if n == "off-topic" else v["title"])), "unsorted")
            if topic == "off-topic":
                continue
            age = (today - dt.date.fromisoformat(v["published"])).days
            rows.append({"video_id": v["id"], "published": v["published"], "days_old": age, "title": v["title"], "channel": ch,
                         "channel_id": cid, "subs": c["subs"], "views": v["views"], "multiple": v["mult"],
                         "baseline": round(v["baseline"]), "minutes": round(v["seconds"] / 60), "topic": topic,
                         "young": int(age < 7), "win": int(v["mult"] >= 1.5 and v["views"] >= 20_000)})
    out = yt.ROOT / "research" / "history"
    out.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise SystemExit("No videos found: is the channel pool empty?")
    path = out / f"{name}-{today}.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["published"]))
    wins = sum(r["win"] for r in rows)
    print(f"{len(rows)} videos from {len({r['channel_id'] for r in rows})} channels, {wins} wins -> {path} (about {yt.used} API units)")
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=100)
    ap.add_argument("--max-channels", type=int, default=250)
    ap.add_argument("--uploads", type=int, default=120)
    ap.add_argument("--name", default="youtube-history")
    a = ap.parse_args()
    build(a.days, a.max_channels, a.uploads, a.name)


if __name__ == "__main__":
    main()
