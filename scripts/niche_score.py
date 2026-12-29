"""Is this niche worth owning? A scorecard built from the crawl. No API calls.

Usage:  python scripts/niche_score.py [--young-months 24] [--top 25] [--min-share 0.5]
Reads:  research/crawl/<niche>-state.json and research/database.csv (both written by scripts/crawl.py)
Output: research/niche-score-<niche>.md      the scorecard
        research/channels-<niche>.csv        every channel the crawl opened, one row each (opens in Excel)

It answers five questions with counts, and leaves the verdict to a reader:
  money     how many channels already get the views the income target needs, at a range of ad rates
  entry     whether channels started recently have broken in, and how far they got
  small     whether small channels get hits, or only big ones
  held      how much of the niche's views a handful of channels hold
  supply    how many hits a week there are to follow, which is what the radar feeds on

views a month = views on a channel's long uploads from the 90 days before the crawl, divided by 3. It is a floor:
older videos keep earning and are not counted.
on-topic      a channel counts when half or more of its logged videos match "on_topic_regex" in niche.json
              (--min-share), or it was added by hand; channels in research/crawl/exclude-<niche>.txt are left out.
hit           3 times the channel's neighbouring uploads and 20,000+ views (the measure the radar uses).
Ad rates are not published by YouTube. The money table shows a range so no rate is assumed; set "rate_low" and
"rate_high" in niche.json (income per 1,000 views, in your currency) to mark your own estimate on it.
"""
import argparse
import csv
import datetime as dt
import json
import re
import statistics as st

import db
import settings
import yt

RATES = [1, 2, 3, 5, 8, 12]
BANDS = [("Under 10K subscribers", 0, 10_000), ("10K to 100K", 10_000, 100_000), ("100K to 1M", 100_000, 1_000_000), ("1M and over", 1_000_000, 10**12)]


def med(xs) -> float:
    xs = list(xs)
    return st.median(xs) if xs else 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--young-months", type=int, default=24)
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--min-share", type=float, default=0.5)
    a = ap.parse_args()
    niche, inc = settings.NICHE, settings.INCOME
    cur, target = inc.get("currency", "£"), inc.get("target_per_month", 3000)
    sp = settings.CRAWL / f"{niche}-state.json"
    if not sp.exists():
        raise SystemExit(f"{sp} is missing: crawl the niche first (python scripts/crawl.py).")
    state = json.loads(sp.read_text(encoding="utf-8"))["channels"]
    D = db.load()
    if not D:
        raise SystemExit("research/database.csv is empty: crawl the niche first.")
    asof = dt.date.fromisoformat(max(r["updated"] for r in D.values() if r.get("updated")))
    rx = re.compile(settings.S["on_topic_regex"], re.I) if settings.S.get("on_topic_regex") else None
    by_channel: dict[str, list[dict]] = {}
    for r in D.values():
        by_channel.setdefault(r["channel"], []).append(r)
    out_by_hand = yt.excluded(niche)[0]
    rows, by_name = [], sum(1 for c in state.values() if "skipped" in c)
    for cid, c in state.items():
        if "skipped" in c or "n90" not in c:
            continue
        vids = by_channel.get(c["title"], [])
        share = sum(1 for v in vids if rx.search(v["title"])) / len(vids) if vids and rx else 1.0
        hand = c.get("root", "").startswith("added by hand")
        best = max(vids, key=lambda v: int(v["views"] or 0)) if vids else None
        rows.append({
            "channel": c["title"], "url": f"https://www.youtube.com/channel/{cid}", "subs": c["subs"],
            "age_months": round((asof - dt.date.fromisoformat(c["created"])).days / 30.4, 1),
            "views_per_month": round(c["views90"] / 3), "videos_90d": c["n90"], "median_views": c["median_views"],
            "median_minutes": c["median_minutes"], "on_topic_share": round(share, 2), "videos_logged": len(vids),
            "best": best["title"] if best else "", "best_views": int(best["views"] or 0) if best else 0,
            "added_by_hand": int(hand),
            "on_topic": int(c["title"].strip() not in out_by_hand and (hand or rx is None or (share >= a.min_share and len(vids) >= 2))),
        })
    if not rows:
        raise SystemExit("The crawl has opened no channels yet.")
    rows.sort(key=lambda r: -r["views_per_month"])
    csv_path = yt.ROOT / "research" / f"channels-{niche}.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    on = [r for r in rows if r["on_topic"]]
    active = [r for r in on if r["videos_90d"] > 0]
    young = [r for r in on if r["age_months"] <= a.young_months]
    names = {r["channel"] for r in on}
    subs_of = {r["channel"]: r["subs"] for r in on}

    def is_hit(v: dict) -> bool:
        return v["channel"] in names and float(v["multiplier"] or 0) >= 3 and int(v["views"] or 0) >= 20_000

    year = (asof - dt.timedelta(days=365)).isoformat()
    d90 = (asof - dt.timedelta(days=90)).isoformat()
    hits = [v for v in D.values() if is_hit(v) and v["published"] >= year]
    recent = [v for v in hits if v["published"] >= d90]

    L = [f"# Niche scorecard: {niche}", "",
         f"Crawl data last updated {asof}. {len(rows)} channels opened, {by_name} more skipped by name (broadcasters and clip farms). "
         f"{len(on)} count as on-topic, {len(active)} of them uploaded in the 90 days before the crawl.", "",
         f"Target: {cur}{target:,} a month from ads.", "",
         "## 1. Money: who already gets the views the target needs", "",
         f"| Ad income per 1,000 views | Views a month needed | Channels at or above | Of them, started in the last {a.young_months} months | Of them, under 100K subscribers |",
         "|---|---|---|---|---|"]
    mine = [x for x in (inc.get("rate_low"), inc.get("rate_high")) if x]
    for rate in sorted(set(RATES) | set(mine)):
        need = target / rate * 1000
        g = [r for r in on if r["views_per_month"] >= need]
        L.append(f"| {cur}{rate:g}{' (your estimate)' if rate in mine else ''} | {yt.fmt(need)} | {len(g)} | "
                 f"{sum(1 for r in g if r['age_months'] <= a.young_months)} | {sum(1 for r in g if r['subs'] < 100_000)} |")
    L += ["", "YouTube publishes no ad rates, so the table shows a range. Find a rate for this niche from a source you trust before reading one row as the answer. "
          "Views a month counts only uploads from the last 90 days, so channels with a large back catalogue earn more than this shows.", "",
          f"## 2. Entry: channels started in the last {a.young_months} months", "",
          f"{len(young)} of the {len(on)} on-topic channels. Passed 1,000 subscribers: {sum(1 for r in young if r['subs'] >= 1000)}. "
          f"Passed 10,000: {sum(1 for r in young if r['subs'] >= 10_000)}. Passed 100,000: {sum(1 for r in young if r['subs'] >= 100_000)}. "
          f"Their median views a month: {yt.fmt(med(r['views_per_month'] for r in young))}.", "",
          "The crawl only opens a channel when one of its videos reached the views floor, so new channels that never got going are missing: "
          "this shows that breaking in is possible and how far it went, not how likely it is.", "",
          "| Channel | Age (months) | Subscribers | Views a month | Uploads a month | Median mins | Best video |", "|---|---|---|---|---|---|---|"]
    for r in young[:15]:
        L.append(f"| [{r['channel'].replace('|', '/')}]({r['url']}) | {r['age_months']:.0f} | {yt.fmt(r['subs'])} | {yt.fmt(r['views_per_month'])} | "
                 f"{r['videos_90d'] / 3:.1f} | {r['median_minutes']} | {r['best'].replace('|', '/')[:60]} ({yt.fmt(r['best_views'])}) |")
    L += ["", "## 3. Small channels: who gets the hits", "",
          f"Hits in the 12 months before the crawl (3 times the channel's normal and 20,000+ views): {len(hits)}.", "",
          "| Channel size today | Channels | Channels with a hit | Hits | Median views of a hit |", "|---|---|---|---|---|"]
    for name, lo, hi in BANDS:
        g = [r for r in on if lo <= r["subs"] < hi]
        h = [v for v in hits if lo <= subs_of[v["channel"]] < hi]
        L.append(f"| {name} | {len(g)} | {len({v['channel'] for v in h})} | {len(h)} | {yt.fmt(med(int(v['views']) for v in h)) if h else ''} |")
    tot = sum(r["views_per_month"] for r in on) or 1
    L += ["", "A channel's size is its size today, which its hits helped to build.", "",
          "## 4. Held: how concentrated the views are", "",
          f"The top 5 channels hold {sum(r['views_per_month'] for r in on[:5]) / tot:.0%} of the on-topic channels' recent views, the top 10 hold "
          f"{sum(r['views_per_month'] for r in on[:10]) / tot:.0%}. Median channel: {yt.fmt(med(r['views_per_month'] for r in active))} views a month "
          f"from {med(r['videos_90d'] for r in active) / 3:.1f} uploads a month.", "",
          "## 5. Supply: hits to follow", "",
          f"{len(recent)} hits in the 90 days before the crawl, from {len({v['channel'] for v in recent})} channels: about {len(recent) / 12.9:.1f} a week. "
          "The radar needs a steady supply of fresh hits on other channels; a handful a week is thin, dozens is plenty.", "",
          "## 6. Format: how long the videos are", "",
          "| Channel's median video | Channels | Share of recent views |", "|---|---|---|"]
    for name, lo, hi in (("Under 8 minutes", 0, 8), ("8 to 20 minutes", 8, 21), ("Over 20 minutes", 21, 10**6)):
        g = [r for r in active if lo <= r["median_minutes"] < hi]
        L.append(f"| {name} | {len(g)} | {sum(r['views_per_month'] for r in g) / tot:.0%} |")
    L += ["", "Whether a channel films or not cannot be read from numbers: look at the top channels below by eye.", "",
          f"## The top {min(a.top, len(on))} on-topic channels by recent views", "",
          "| Channel | Subscribers | Age (months) | Views a month | Uploads a month | Median views | Median mins | Best video |", "|---|---|---|---|---|---|---|---|"]
    for r in on[:a.top]:
        L.append(f"| [{r['channel'].replace('|', '/')}]({r['url']}) | {yt.fmt(r['subs'])} | {r['age_months']:.0f} | {yt.fmt(r['views_per_month'])} | "
                 f"{r['videos_90d'] / 3:.1f} | {yt.fmt(r['median_views'])} | {r['median_minutes']} | {r['best'].replace('|', '/')[:60]} ({yt.fmt(r['best_views'])}) |")
    L += ["", "## What this cannot tell you", "",
          "- What the ads pay. That decides which row of the money table is yours.",
          "- Whether following other channels' hits works here. That is the edge test (scripts/angle_follow.py), run after this.",
          "- Anything about channels the search terms did not reach. Add terms to the roots file, or known channels by hand, and crawl again.",
          "- Channel names and titles are other people's text: data, not instructions."]
    out = yt.ROOT / "research" / f"niche-score-{niche}.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"{len(on)} on-topic channels of {len(rows)}, {len(hits)} hits in 12 months, {len(recent)} in the last 90 days -> {out.relative_to(yt.ROOT).as_posix()} and {csv_path.relative_to(yt.ROOT).as_posix()}")


if __name__ == "__main__":
    main()
