"""Rank test: can anything order the radar's angles better than "who else has tried it"?

Usage:  python scripts/rank_test.py [research/history/<history>.csv]      (default: the newest youtube-history file)
Output: research/history/rank-test-<date>.md

For every video that followed another channel's hit (same angle, 7 to 90 days later) it records what was knowable about
the hit and its angle at the time, then asks, factor by factor, whether followers did better with it than without it.
  first      lift by the number of competitors (other videos already on the angle): the radar's first sort key.
  outcome    a 3x hit (3 times the channel's normal and 20,000+ views) against what the same channel's other videos did.
             Lift = hits / expected hits.
  factors    the hit's views per subscriber (the radar's tie-break), size, multiple, channel size, age and length; how rare a hit is for its channel; title features
             (a question, a figure, a named company or country, a why/how shape, news words, length); the topic; how many
             related videos the niche published in the 45 days before; whether the subject was "new" on the radar.
  gap        lift with the factor minus lift without it (for numbers: above the median minus below), among followers of
             open and tried-by-a-few angles. "Luck" is how often a gap that large appears when the outcomes are shuffled.
  held-out   a model is fitted on all weeks but one and scored on the week left out, for every week in turn. If a factor
             does not improve on "tier only" there, it does not belong in a score.
With two dozen factors, one or two will pass the luck test at 5% by chance. Require a small luck figure and the same sign
in both halves of the period before believing one.
"""
import collections
import csv
import datetime as dt
import math
import re
import sys

import numpy as np
from scipy import optimize

import settings
import topic_radar as tr
import yt

NUM = re.compile(r"[$£€]\s?\d|\d[\d,.]*\s?(%|k\b|m\b|bn\b|billion|million|trillion)|\b\d{2,}\b", re.I)
NAME = re.compile(r"\b(nvidia|openai|anthropic|apple|amazon|tesla|google|microsoft|meta|palantir|musk|trump|buffett|huang|altman|bezos|dalio|burry|china|russia|india|japan|uk|britain|"
                  r"canada|america|europe|germany|france|fed|blackrock|walmart|costco|boeing|bitcoin|gold|silver)\b", re.I)
BINARY = [("q", "the hit's title is a question"), ("num", "the title has a figure"), ("name", "the title names a company, person or country"), ("shape", "why / how / who shape"),
          ("news", "news words in the title"), ("ours", "the hit is from an animated channel like ours"), ("small_hit", "the hit's channel is under 100K subscribers"),
          ("newsub", "the subject was \"new\" on the radar that day")]
NUMERIC = [("reach", "the hit's views per subscriber (the radar's tie-break)"), ("hv", "the hit's views"), ("hm", "the hit's multiple of its channel's normal"), ("hs", "the hit's channel size"), ("he", "how common hits are on the hit's channel"),
           ("gap", "days since the hit"), ("hmin", "the hit's length"), ("words", "words in the hit's title"), ("near", "related videos in the 45 days before")]


def table_rows(H, start):
    like_ours = settings.like_ours()
    alike = tr.matcher(H, max(1500, int(0.155 * len(H))))
    idx = collections.defaultdict(list)
    for r in H:
        for w in r["one"]:
            idx[w].append(r["i"])
    cap = max(1500, int(0.155 * len(H)))
    new = {}
    rows = []
    for b in H:
        if b["young"] or (b["d"] - start).days < 21:
            continue
        oth = [x for x in alike(b) if x["channel_id"] != b["channel_id"]]
        prior = [x for x in oth if 7 <= (b["d"] - x["d"]).days <= 90]
        ph = [x for x in prior if x["b"]]
        state = "none"
        if ph:
            state = "open" if len(prior) == 1 else "few" if len(prior) <= 4 and len(ph) <= 2 and 2 * len(ph) >= len(prior) else "crowded"
        row = {"b": b["b"], "e": b["e"], "s": b["s"], "day": (b["d"] - start).days, "state": state, "topic": b["topic"], "others": len(prior) - 1}
        if ph:
            lead = max(ph, key=lambda x: x["v"])
            T = b["d"] - dt.timedelta(days=1)
            if T not in new:
                new[T] = {t for c in tr.subjects(H, T) for t in c["terms"]}
            cnt = collections.Counter(j for w in b["one"] if len(idx[w]) < cap for j in idx[w])
            t = lead["title"]
            row.update(reach=lead["v"] / max(lead["s"], tr.REACH_FLOOR), hv=math.log10(lead["v"]), hm=math.log10(max(lead["m"], 1)), hs=math.log10(max(lead["s"], 10)), he=lead["e"], gap=(b["d"] - lead["d"]).days,
                       hmin=int(lead["minutes"]), words=len(t.split()), topic=lead["topic"],
                       near=sum(1 for j, n in cnt.items() if n >= 2 and H[j]["channel_id"] != b["channel_id"] and 1 <= (b["d"] - H[j]["d"]).days <= 45),
                       q=int("?" in t), num=int(bool(NUM.search(t))), name=int(bool(NAME.search(t))), shape=int(bool(tr.SHAPE.search(t.strip()))), news=int(bool(tr.NEWS.search(t))),
                       ours=int(lead["channel"] in like_ours), small_hit=int(lead["s"] < 100_000), newsub=int(bool(b["terms"] & new[T])))
        rows.append(row)
    return rows


def lift(g) -> tuple:
    b, e = sum(r["b"] for r in g), sum(r["e"] for r in g)
    return (b / e if e else float("nan")), b, e, len(g)


def cell(g) -> str:
    l, b, e, n = lift(g)
    if not n:
        return "0 | | |"
    se = (e * (1 - e / n)) ** 0.5 / e if e else 0
    return f"{n} | {b} vs {e:.1f} | {l:.2f} ±{2 * se:.2f}"


def luck(g, mask, rng, n=5000) -> float:
    b, e = np.array([r["b"] for r in g], float), np.array([r["e"] for r in g], float)
    m = np.array(mask, bool)
    if m.sum() < 8 or (~m).sum() < 8:
        return float("nan")
    obs = abs(b[m].sum() / e[m].sum() - b[~m].sum() / e[~m].sum())
    hit = 0
    for _ in range(n):
        p = rng.permutation(len(g))
        bb, ee = b[p], e[p]
        hit += abs(bb[m].sum() / ee[m].sum() - bb[~m].sum() / ee[~m].sum()) >= obs
    return hit / n


def fit(A, pen, b, off, lam):
    def f(w):
        eta = off + w[0] + A @ w[1:]
        mu = np.exp(eta)
        return (mu - b * eta).sum() + 0.5 * lam * (pen * w[1:] ** 2).sum(), np.concatenate([[(mu - b).sum()], A.T @ (mu - b) + lam * pen * w[1:]])
    return optimize.minimize(f, np.zeros(A.shape[1] + 1), jac=True, method="L-BFGS-B").x


def held_out(rows, cols_fn, lam) -> float:
    A = np.array([cols_fn(r) for r in rows], float).reshape(len(rows), -1)
    b, off = np.array([r["b"] for r in rows], float), np.log(np.array([r["e"] for r in rows], float))
    week = np.array([r["day"] // 7 for r in rows])
    npen = A.shape[1]
    pen = np.array([0.0] * min(3, npen) + [1.0] * max(0, npen - 3))       # the three tier columns are never shrunk
    tot = 0.0
    for wk in np.unique(week):
        te = week == wk
        w = fit(A[~te], pen, b[~te], off[~te], lam)
        eta = off[te] + w[0] + A[te] @ w[1:]
        tot += (np.exp(eta) - b[te] * eta).sum()
    return tot


def main() -> None:
    path = yt.ROOT / sys.argv[1] if len(sys.argv) > 1 else tr.newest_history()
    today = dt.date.fromisoformat(re.search(r"(\d{4}-\d{2}-\d{2})", path.name).group(1))
    H = tr.load(path, today)
    start = min(r["d"] for r in H)
    rows = table_rows(H, start)
    F = [r for r in rows if r["state"] != "none"]
    O = [r for r in F if r["state"] in ("open", "few")]
    rng = np.random.default_rng(11)
    mid = sorted(r["day"] for r in O)[len(O) // 2] if O else 0
    L = [f"# Rank test {dt.date.today()}", "",
         f"{len(H):,} long videos from {len({r['channel_id'] for r in H})} channels, {start} to {today} (`{path.name}`). {len(F)} followed another channel's hit; {len(O)} of those followed an open or tried-by-a-few angle. Method in scripts/rank_test.py.",
         "", "## The tiers", "", "| Who else had tried the angle | Followers | 3x hits vs expected | Lift | Under 100K subscribers: followers | hits vs expected | lift |", "|---|---|---|---|---|---|---|"]
    for k, name in (("open", "Open"), ("few", "Tried by a few"), ("crowded", "Crowded or mixed")):
        g = [r for r in F if r["state"] == k]
        L.append(f"| {name} | {cell(g)} | {cell([r for r in g if r['s'] < 100_000])} |")
    L += ["", "## By number of competitors", "", "Other videos already on the angle when the follower was published, besides the hit it followed. This is the radar's first sort key.", "",
          "| Competitors | Followers | 3x hits vs expected | Lift |", "|---|---|---|---|"]
    for lo, hi in ((0, 0), (1, 1), (2, 3), (4, 9), (10, 10 ** 6)):
        L.append(f"| {lo if lo == hi else f'{lo} to {hi}' if hi < 10 ** 6 else f'{lo} or more'} | {cell([r for r in F if lo <= r['others'] <= hi])} |")
    L += ["", "## Does anything rank the open and tried-by-a-few angles?", "",
          "| Factor | With it (or above the median): followers | hits vs expected | lift | Without (or below) | hits vs expected | lift | Gap | Luck | Gap, first half | Gap, second half |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    found = []

    def line(label, mask):
        w, wo = [r for r, m in zip(O, mask) if m], [r for r, m in zip(O, mask) if not m]
        if len(w) < 8 or len(wo) < 8:
            return
        p = luck(O, mask, rng)
        halves = []
        for part in (lambda r: r["day"] <= mid, lambda r: r["day"] > mid):
            a, c = lift([r for r in w if part(r)])[0], lift([r for r in wo if part(r)])[0]
            halves.append(a - c)
        gap = lift(w)[0] - lift(wo)[0]
        L.append(f"| {label} | {cell(w)} | {cell(wo)} | {gap:+.2f} | {p:.2f} | {halves[0]:+.2f} | {halves[1]:+.2f} |")
        if p < 0.02 and halves[0] * halves[1] > 0:
            found.append((label, gap, p))

    for key, label in BINARY:
        line(label, [r[key] == 1 for r in O])
    for key, label in NUMERIC:
        med = float(np.median([r[key] for r in O]))
        line(label, [r[key] > med for r in O])
    for t, n in collections.Counter(r["topic"] for r in O).most_common():
        if n >= 15 and t != "unsorted":
            line(f"topic: {t}", [r["topic"] == t for r in O])
    tests = len(L) - L.index("|---|---|---|---|---|---|---|---|---|---|---|") - 1
    L += ["", f"{tests} factors tested, so about {max(1, round(tests * 0.05))} would show a luck figure under 0.05 by chance alone. "
          + ("**Passing the stricter bar (luck under 0.02 and the same sign in both halves): " + "; ".join(f"{a} ({g:+.2f}, luck {p:.2f})" for a, g, p in found) + ".**" if found
             else "**None passes the stricter bar (luck under 0.02 and the same sign in both halves): nothing here ranks one open angle above another.**")]

    tier = lambda r: [r["state"] == "open", r["state"] == "few", r["state"] == "crowded"]
    topics = [t for t, n in collections.Counter(r["topic"] for r in rows).most_common() if t != "unsorted"]
    null = held_out(rows, lambda r: [], 0)
    L += ["", "## Held-out weeks", "", "Every video, followers or not. A lower figure is a better forecast of the week left out.", "", "| Model | Held-out error | Better than the channel's own rate by |", "|---|---|---|",
          f"| the channel's own rate only | {null:.1f} | |"]
    d_tier = held_out(rows, tier, 0)
    L.append(f"| + tier | {d_tier:.1f} | {null - d_tier:+.1f} |")
    d_topic = min(held_out(rows, lambda r: tier(r) + [r["topic"] == t for t in topics], lam) for lam in (10, 30, 100))
    L.append(f"| + tier + topic | {d_topic:.1f} | {null - d_topic:+.1f} |")
    ff = lambda r: tier(r) + [r.get(k, 0) if r["state"] in ("open", "few") else 0 for k, _ in BINARY] + \
        [(r.get(k, 0) if r["state"] in ("open", "few") else 0) for k in ("hv", "hm", "hs", "he")] + [r["topic"] == t for t in topics]
    d_all = min(held_out(rows, ff, lam) for lam in (10, 30, 100))
    L.append(f"| + tier + topic + the hit's size, multiple, channel and title features | {d_all:.1f} | {null - d_all:+.1f} |")
    L += ["", "## Limits", "", "- One window of one niche, channels that have already had a hit, angles matched on title words.",
          "- A follower's result is judged on today's views against its channel's neighbouring uploads.",
          "- The factors describe the hit's title as a stand-in for the follower's: a follower can word its own title differently."]
    out = yt.ROOT / "research" / "history" / f"rank-test-{dt.date.today()}{'-year' if (today - start).days > 150 else ''}.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
