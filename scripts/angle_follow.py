"""Proven-angle test: does a video do better when another channel already had a hit with the same angle?

Usage:  python scripts/angle_follow.py research/history/youtube-history-<date>.csv [--list 40]
Output: research/history/angle-follow-<date>.md  and  research/history/angle-open-<date>.csv (hits nobody has followed yet)

Method
  angle     two titles share an angle when they have 3+ content words in common and overlap by a third or more
            (words in common / words in either, after dropping filler words). Different channels only.
  hit       3 times the channel's normal and 20,000+ views.
  followed  the video came 7 to 90 days after a hit with the same angle on another channel: long enough to have
            seen that it won. "Preceded" is the placebo: it came 7 to 90 days BEFORE such a hit.
  expected  what the SAME channel's other long videos did. Lift = actual / expected.
"""
import argparse
import collections
import csv
import datetime as dt
import re
import statistics

import yt

STOP = set("the a an of to in on for and or is are was be it its this that these those with as at by from you your my we our i they their he she his her will can just now new not no all about into after before than then so if do does did has have had what why how who when where which here s t re ve ll vs up out more most over get got going go gets very really actually explained".split())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("history")
    ap.add_argument("--list", type=int, default=40)
    a = ap.parse_args()
    H = [r for r in csv.DictReader(open(a.history, encoding="utf-8-sig")) if r["young"] == "0"]
    for i, r in enumerate(H):
        r["i"], r["d"], r["w"], r["m"], r["v"], r["s"] = i, dt.date.fromisoformat(r["published"][:10]), int(r["win"]), float(r["multiple"]), int(r["views"]), int(r["subs"])
        r["b"] = int(r["m"] >= 3 and r["v"] >= 20_000)
        r["tok"] = {t for t in re.findall(r"[a-z0-9$£%]+", r["title"].lower().replace("\u2019", "'").replace("'", "")) if t not in STOP and len(t) > 1}
    base = {k: sum(r[k] for r in H) / len(H) for k in "wb"}
    cn, cw = collections.Counter(r["channel_id"] for r in H), {k: collections.Counter() for k in "wb"}
    for r in H:
        for k in "wb":
            cw[k][r["channel_id"]] += r[k]
    for r in H:
        c = r["channel_id"]
        r["e"] = {k: (cw[k][c] - r[k] + 5 * base[k]) / (cn[c] - 1 + 5) for k in "wb"}
    idx = collections.defaultdict(list)
    for r in H:
        for t in r["tok"]:
            idx[t].append(r["i"])

    def alike(b: dict, lo: int, hi: int) -> list[tuple[dict, float]]:
        """Other channels' videos with b's angle, published lo..hi days before b (negative = after)."""
        cnt = collections.Counter(j for t in b["tok"] if len(idx[t]) < 1500 for j in idx[t])
        out = []
        for j, n in cnt.items():
            x = H[j]
            if n >= 3 and x["channel_id"] != b["channel_id"] and lo <= (b["d"] - x["d"]).days <= hi:
                sim = len(x["tok"] & b["tok"]) / len(x["tok"] | b["tok"])
                if sim >= 0.34:
                    out.append((x, sim))
        return out

    for b in H:
        b["prior"], b["later"] = alike(b, 7, 90), alike(b, -90, -7)
        b["prior_hits"] = [(x, s) for x, s in b["prior"] if x["b"]]
        b["soon"] = [x for x, s in alike(b, 1, 6) if x["b"]]

    def row(name: str, g: list) -> str:
        if not g:
            return f"| {name} | 0 | | | |"
        c = []
        for k in "wb":
            n, e = sum(r[k] for r in g), sum(r["e"][k] for r in g)
            se = (e * (1 - e / len(g))) ** 0.5 / e if e else 0
            c.append(f"{n / e:.2f} ±{2 * se:.2f} ({n} vs {e:.0f})")
        return f"| {name} | {len(g)} | {c[0]} | {c[1]} | {int(statistics.median(r['v'] for r in g)):,} |"

    def table(title: str, rows: list, note: str = "") -> list[str]:
        return ["", f"## {title}", ""] + ([note, ""] if note else []) + ["| | Videos | Wins (1.5x): lift (actual vs expected) | Big hits (3x) | Median views |", "|---|---|---|---|---|"] + [row(n, g) for n, g in rows]

    fol = [b for b in H if b["prior_hits"]]
    non = [b for b in H if b["prior"] and not b["prior_hits"]]
    small = lambda g: [b for b in g if b["s"] < 100_000]
    mid = min(r["d"] for r in H) + (max(r["d"] for r in H) - min(r["d"] for r in H)) / 2
    near = lambda b: min((b["d"] - x["d"]).days for x, s in b["prior_hits"])
    L = [f"# Proven-angle test {dt.date.today()}", "",
         f"{len(H):,} long videos from {len(cn)} niche channels, {min(r['d'] for r in H)} to {max(r['d'] for r in H)}. {sum(r['b'] for r in H)} were hits (3x the channel's normal and 20,000+ views); "
         f"{len({x['video_id'] for b in fol for x, s in b['prior_hits']})} of those were later followed by another channel. Method in scripts/angle_follow.py."]
    L += table("Does following a proven angle pay?", [
        ("followed a hit: same angle, another channel, 7 to 90 days earlier", fol), ("same, channels under 100,000 subscribers", small(fol)),
        ("followed an angle that had NOT hit", non), ("same, channels under 100,000 subscribers", small(non)),
        ("followed a hit within 1 to 6 days (too soon to know it won)", [b for b in H if b["soon"] and not b["prior_hits"]]),
        ("placebo: came 7 to 90 days BEFORE a hit with the same angle", [b for b in H if not b["prior_hits"] and any(x["b"] for x, s in b["later"])]),
        ("every other video", [b for b in H if not b["prior"]])])
    L += table("Checks on the followers of a hit", [
        ("first half of the period", [b for b in fol if b["d"] < mid]), ("second half", [b for b in fol if b["d"] >= mid]),
        ("near copy of the title (overlap 0.6+)", [b for b in fol if any(s >= 0.6 for x, s in b["prior_hits"])]),
        ("same angle, reworded (0.34 to 0.6)", [b for b in fol if not any(s >= 0.6 for x, s in b["prior_hits"])]),
        ("7 to 13 days after the hit", [b for b in fol if near(b) <= 13]), ("14 to 27 days", [b for b in fol if 14 <= near(b) <= 27]),
        ("28 to 55 days", [b for b in fol if 28 <= near(b) <= 55]), ("56 to 90 days", [b for b in fol if near(b) >= 56]),
        ("the only follower so far (1 earlier look-alike)", [b for b in fol if len(b["prior"]) == 1]), ("2 to 4 earlier look-alikes", [b for b in fol if 2 <= len(b["prior"]) <= 4]),
        ("5 or more (crowded)", [b for b in fol if len(b["prior"]) >= 5]),
        ("following channel under 20K subscribers", [b for b in fol if b["s"] < 20_000]), ("20K to 100K", [b for b in fol if 20_000 <= b["s"] < 100_000]), ("100K or more", [b for b in fol if b["s"] >= 100_000]),
        ("the hit came from a channel under 100K", [b for b in fol if any(x["s"] < 100_000 for x, s in b["prior_hits"])])])
    f20 = [b for b in fol if b["s"] < 20_000]
    o20 = [b for b in H if b["s"] < 20_000 and not b["prior_hits"]]
    L += ["", "## What a channel under 20,000 subscribers got", "", "| | Videos | Median views | Reached 20K views | Reached 100K views | 3x the channel's normal |", "|---|---|---|---|---|---|"]
    for n, g in (("followed a hit", f20), ("everything else", o20)):
        L.append(f"| {n} | {len(g)} | {int(statistics.median(b['v'] for b in g)):,} | {sum(b['v'] >= 20_000 for b in g) / len(g):.0%} | {sum(b['v'] >= 100_000 for b in g) / len(g):.0%} | {sum(b['b'] for b in g) / len(g):.0%} |")
    L += ["", f"Followers of a hit: median {statistics.median(b['m'] for b in fol):.1f}x their channel's normal, {sum(b['m'] < 0.7 for b in fol) / len(fol):.0%} under 0.7x. All videos: median {statistics.median(b['m'] for b in H):.1f}x, {sum(b['m'] < 0.7 for b in H) / len(H):.0%} under 0.7x."]
    L += ["", "## The best followers", "", "| Follower | Channel | Result | The hit it followed | Days later |", "|---|---|---|---|---|"]
    for b in sorted(fol, key=lambda b: -b["m"])[:20]:
        x = max(b["prior_hits"], key=lambda p: p[1])[0]
        L.append(f"| [{b['title'][:70]}](https://www.youtube.com/watch?v={b['video_id']}) | {b['channel']} | {yt.fmt(b['v'])}, {b['m']:.0f}x | [{x['title'][:60]}](https://www.youtube.com/watch?v={x['video_id']}) ({x['channel']}, {yt.fmt(x['v'])}) | {(b['d'] - x['d']).days} |")
    followed = {x["video_id"] for b in H for x, s in b["prior_hits"]} | {x["video_id"] for b in H for x in b["soon"]}
    last = max(r["d"] for r in H)
    opened = sorted((r for r in H if r["b"] and r["video_id"] not in followed and 7 <= (last - r["d"]).days <= 60), key=lambda r: -r["m"])
    L += ["", f"## Hits from the last 7 to 60 days that no other channel has followed ({len(opened)} in all, top {a.list})", "", "| Hit | Channel | Subscribers | Views | Result | Published |", "|---|---|---|---|---|---|"]
    for r in opened[:a.list]:
        L.append(f"| [{r['title'][:80]}](https://www.youtube.com/watch?v={r['video_id']}) | {r['channel']} | {yt.fmt(r['s'])} | {yt.fmt(r['v'])} | {r['m']:.0f}x | {r['d']} |")
    out = yt.ROOT / "research" / "history"
    (out / f"angle-follow-{dt.date.today()}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    with (out / f"angle-open-{dt.date.today()}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["title", "channel", "subs", "views", "multiple", "published", "url"])
        w.writerows([r["title"], r["channel"], r["s"], r["v"], r["m"], r["d"], f"https://www.youtube.com/watch?v={r['video_id']}"] for r in opened)
    cut = next(i for i, line in enumerate(L) if line.startswith("## The best followers"))
    print("\n".join(L[:cut]))


if __name__ == "__main__":
    main()
