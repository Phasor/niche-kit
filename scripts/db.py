"""The research database: one row per video, in research/database.csv (opens in Excel).

Layout follows the "YouTube Research Database" slide in source 1:
video, channel, views, multiplier, rarity, topic, title format, why it won. Flops are kept.

The measured columns are refreshed every time a tool sees the video again.
The judgement columns (topic, title_format, why_it_won, notes) are never overwritten
once filled in, so they can be edited by hand or by Claude.

Usage:
  python scripts/db.py                      summary of what is in the database
  python scripts/db.py --formats            each title format's median and range, pooled over every run
  python scripts/db.py --todo [N]           rows still missing topic / format / why
  python scripts/db.py --set <video id> topic="..." title_format="..." why_it_won="..."
"""
import csv
import datetime as dt
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "research" / "database.csv"

MEASURED = ["video_id", "title", "channel", "subs", "views", "baseline", "multiplier", "rarity",
            "rarity_share", "published", "minutes", "comments_per_1k", "url", "found_via", "updated"]
JUDGED = ["topic", "title_format", "why_it_won", "notes"]
COLUMNS = ["video_id", "title", "channel", "views", "multiplier", "rarity", "topic", "title_format",
           "why_it_won", "subs", "baseline", "rarity_share", "published", "minutes",
           "comments_per_1k", "found_via", "notes", "url", "updated"]


def rarity_label(share: float) -> str:
    """share = fraction of the channel's videos that did at least this well."""
    if share <= 0.02:
        return "Ultra rare"
    if share <= 0.05:
        return "Very rare"
    if share <= 0.15:
        return "Rare"
    return "Common"


def load() -> dict[str, dict]:
    if not PATH.exists():
        return {}
    with PATH.open(encoding="utf-8-sig", newline="") as f:
        return {r["video_id"]: r for r in csv.DictReader(f)}


def save(rows: dict[str, dict]) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows.values(), key=lambda r: -float(r.get("multiplier") or 0))
    with PATH.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(ordered)


def upsert(videos: list[dict], found_via: str, title_format: str = "") -> int:
    """videos: scored rows from yt.score(), each with 'subs' added. Returns how many were new."""
    rows, new = load(), 0
    for v in videos:
        old = rows.get(v["id"], {})
        new += not old
        via = old.get("found_via", "")
        if found_via and found_via not in via.split("; "):
            via = f"{via}; {found_via}".strip("; ")
        rows[v["id"]] = {
            **{k: old.get(k, "") for k in JUDGED},
            "video_id": v["id"], "title": v["title"], "channel": v["channel"],
            "subs": v.get("subs", old.get("subs", "")), "views": v["views"],
            "baseline": round(v["baseline"]), "multiplier": v["mult"],
            "rarity": rarity_label(v["rarity"]), "rarity_share": v["rarity"],
            "published": v["published"], "minutes": v["seconds"] // 60,
            "comments_per_1k": round(v["comments"] / v["views"] * 1000, 2) if v["views"] else 0,
            "url": f"https://www.youtube.com/watch?v={v['id']}",
            "found_via": via, "updated": dt.date.today().isoformat(),
        }
        if title_format and not rows[v["id"]]["title_format"]:
            rows[v["id"]]["title_format"] = title_format
    save(rows)
    return new


def main() -> None:
    args = sys.argv[1:]
    rows = load()
    if args[:1] == ["--set"]:
        vid = args[1]
        if vid not in rows:
            sys.exit(f"{vid} is not in the database")
        for pair in args[2:]:
            k, _, val = pair.partition("=")
            if k not in JUDGED:
                sys.exit(f"Can only set: {', '.join(JUDGED)}")
            rows[vid][k] = val
        save(rows)
        print(f"Updated {rows[vid]['title']}")
    elif args[:1] == ["--formats"]:
        import statistics as st
        groups: dict[str, list[dict]] = {}
        for r in rows.values():
            if r["title_format"]:
                groups.setdefault(r["title_format"], []).append(r)
        print("| Format | Uses | Median | Middle half | Reach 3x | Under 1x | Median, channels with 1K+ baseline |")
        print("|---|---|---|---|---|---|---|")
        for name, g in sorted(groups.items(), key=lambda kv: -st.median(float(r["multiplier"]) for r in kv[1])):
            m = [float(r["multiplier"]) for r in g]
            if len(m) < 4:
                continue
            q1, med, q3 = st.quantiles(m, n=4)
            big = [float(r["multiplier"]) for r in g if float(r["baseline"] or 0) >= 1000]
            solid = f"{st.median(big):.1f}x ({len(big)} uses)" if big else "none"
            print(f"| {name} | {len(m)} | {med:.1f}x | {q1:.1f}x to {q3:.1f}x | "
                  f"{sum(x >= 3 for x in m) / len(m):.0%} | {sum(x < 1 for x in m) / len(m):.0%} | {solid} |")
    elif args[:1] == ["--todo"]:
        n = int(args[1]) if len(args) > 1 else 30
        todo = [r for r in rows.values() if not (r["topic"] and r["title_format"] and r["why_it_won"])]
        todo.sort(key=lambda r: -float(r["multiplier"] or 0))
        print(f"{len(todo)} rows need topic / title format / why it won. Top {min(n, len(todo))}:")
        for r in todo[:n]:
            print(f"{r['video_id']}  {r['multiplier']:>6}x  {r['rarity']:<10} {r['channel'][:22]:<22} {r['title'][:90]}")
    else:
        print(f"{len(rows)} videos from {len({r['channel'] for r in rows.values()})} channels in {PATH}")
        for label, n in Counter(r["rarity"] for r in rows.values()).most_common():
            print(f"  {label}: {n}")
        done = sum(1 for r in rows.values() if r["why_it_won"])
        print(f"  with a 'why it won': {done}")


if __name__ == "__main__":
    main()
