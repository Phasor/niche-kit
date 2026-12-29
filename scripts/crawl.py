"""Depth-first crawl of a niche: search terms -> successful videos -> their channels -> outliers.

Usage:  python scripts/crawl.py [research/crawl/roots-<niche>.txt] [--per-root 100] [--channels-per-root 40] [--redo] [--add CHANNEL_ID ...]
Output: rows in research/database.csv, a log in research/crawl/<niche>-log.md,
        and research/crawl/<niche>-state.json so a later run carries on where this one stopped.

With no file named it reads research/crawl/roots-<niche>.txt for the niche in niche.json.

For each search term (root):
  1. read the top results from YouTube's own search (yt-dlp, no API quota);
  2. keep long-form videos from the last --days days;
  3. a result has "succeeded" if it has at least --min-views views: open its channel (once ever);
  4. score the channel's recent uploads and log its outliers (--min-mult and above);
  5. log every on-topic search result too, winners and flops, so each topic's floor and ceiling can be read.

Broadcasters and clip farms are kept out by name with research/crawl/exclude-channels.txt (one regex per line),
not by size: a size limit once dropped a large channel that belonged in the niche.
--redo searches every term again with the current settings; channels already opened are kept, not re-read.
The run stops cleanly before the daily API quota runs out and can be resumed the next day.

About 5 API units for each channel opened, so up to about 200 a search term.
"""
import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

import db
import settings
import yt


def search(query: str, n: int) -> list[str]:
    r = subprocess.run(
        [sys.executable, "-m", "yt_dlp", f"ytsearch{n}:{query}", "--flat-playlist",
         "--dump-json", "--no-warnings", "--ignore-errors"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    ids = []
    for line in r.stdout.splitlines():
        try:
            v = json.loads(line)
        except json.JSONDecodeError:
            continue
        if v.get("id") and len(v["id"]) == 11:
            ids.append(v["id"])
    return ids


def record(state: dict, cid: str, c: dict, scored: list[dict], root: str,
           min_mult: float, cutoff: str, d90: str) -> int:
    """Log a channel's outliers to the database and its summary to the crawl state."""
    out = [{**s, "subs": c["subs"]} for s in scored if s["mult"] >= min_mult and s["published"] >= cutoff]
    db.upsert(out, f"crawl: {root} > {c['title']}")
    state["channels"][cid] = {
        "title": c["title"], "subs": c["subs"], "created": c["created"],
        "median_views": int(sorted(s["views"] for s in scored)[len(scored) // 2]) if scored else 0,
        "total_views": c["total_views"], "video_count": c["video_count"],
        "n90": sum(1 for s in scored if s["published"] >= d90),
        "views90": sum(s["views"] for s in scored if s["published"] >= d90),
        "median_minutes": int(sorted(s["seconds"] for s in scored)[len(scored) // 2] / 60) if scored else 0,
        "root": root,
        "scored": {s["id"]: [s["mult"], s["rarity"], s["baseline"]] for s in scored},
    }
    return len(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("roots", nargs="?", default=str(settings.CRAWL / f"roots-{settings.NICHE}.txt"))
    ap.add_argument("--per-root", type=int, default=100, help="search results read per term")
    ap.add_argument("--channels-per-root", type=int, default=40, help="new channels opened per term")
    ap.add_argument("--min-views", type=int, default=5_000)
    ap.add_argument("--min-mult", type=float, default=3.0)
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--uploads", type=int, default=100, help="uploads read per channel")
    ap.add_argument("--redo", action="store_true", help="search every term again; keep channels already opened")
    ap.add_argument("--quota", type=int, default=8000, help="stop before using more API units than this")
    ap.add_argument("--add", nargs="*", default=[], metavar="CHANNEL_ID",
                    help="open these channels whatever their size (for known players the size limit skipped)")
    a = ap.parse_args()

    roots_path = Path(a.roots)
    niche = roots_path.stem.replace("roots-", "")
    state_path = roots_path.with_name(f"{niche}-state.json")
    log_path = roots_path.with_name(f"{niche}-log.md")
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"roots": [], "channels": {}}
    roots = [l.strip() for l in roots_path.read_text(encoding="utf-8").splitlines()
             if l.strip() and not l.startswith("#")]
    cutoff = (dt.date.today() - dt.timedelta(days=a.days)).isoformat()
    d90 = (dt.date.today() - dt.timedelta(days=90)).isoformat()
    log = [] if log_path.exists() else [f"# Crawl log: {niche}", ""]
    ex_path = yt.ROOT / "research" / "crawl" / "exclude-channels.txt"
    exclude = re.compile("|".join(l.strip() for l in ex_path.read_text(encoding="utf-8").splitlines()
                                  if l.strip() and not l.startswith("#")), re.I) if ex_path.exists() else None
    if a.redo:
        state["roots"] = []
        state["channels"] = {k: v for k, v in state["channels"].items() if "skipped" not in v}
        log += ["", f"## Wider re-run {dt.date.today()} (--per-root {a.per_root}, --channels-per-root {a.channels_per_root}, "
                    f"--min-views {a.min_views})", ""]

    for cid in a.add:
        c = yt.channel(cid)
        n = record(state, cid, c, yt.score(yt.uploads(c["uploads"], a.uploads)), f"added by hand ({niche})",
                   a.min_mult, cutoff, d90)
        state_path.write_text(json.dumps(state), encoding="utf-8")
        line = f"- **added by hand: {c['title']}**: {n} outliers logged from its last {a.uploads} uploads"
        log.append(line)
        print(line, flush=True)

    for root in roots:
        if root in state["roots"]:
            continue
        if yt.used > a.quota:
            print(f"Stopped before '{root}': {yt.used} API units used. Run again tomorrow to carry on.", flush=True)
            break
        hits = [v for v in yt.videos(search(root, a.per_root))
                if v["seconds"] > yt.SHORT_MAX and not v["live"] and v["published"] >= cutoff]
        opened, logged_hits, logged_outliers = 0, 0, 0
        for v in hits:
            cid = v["channel_id"]
            if cid not in state["channels"]:
                if v["views"] < a.min_views or opened >= a.channels_per_root:
                    continue
                try:
                    c = yt.channel(cid)
                    if exclude and exclude.search(c["title"]):
                        state["channels"][cid] = {"title": c["title"], "skipped": "excluded by name"}
                        continue
                    scored = yt.score(yt.uploads(c["uploads"], a.uploads))
                except (ValueError, RuntimeError) as e:
                    print(f"  skipped {v['channel']}: {e}", file=sys.stderr)
                    continue
                opened += 1
                logged_outliers += record(state, cid, c, scored, root, a.min_mult, cutoff, d90)
            ch = state["channels"][cid]
            sc = ch.get("scored", {}).get(v["id"])
            if sc:  # the search result itself, win or flop
                db.upsert([{**v, "mult": sc[0], "rarity": sc[1], "baseline": sc[2], "subs": ch["subs"]}],
                          f"search: {root}")
                logged_hits += 1
        state["roots"].append(root)
        state_path.write_text(json.dumps(state), encoding="utf-8")
        line = (f"- **{root}**: {len(hits)} recent long-form results, {opened} new channels opened, "
                f"{logged_outliers} outliers and {logged_hits} search results logged")
        log.append(line)
        print(line, flush=True)

    with log_path.open("a", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
    print(f"Done. Channels seen: {len(state['channels'])}. API units used: about {yt.used}")


if __name__ == "__main__":
    main()
