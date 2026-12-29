"""Which features of a video's own title go with beating its channel's normal?

Usage:  python scripts/title_test.py [research/history/<history>.csv]      (default: the newest year-history file)
Output: research/history/title-test-<date>.md

Every video a week old or more is scored as in the radar: a hit is 3 times the channel's neighbouring uploads and
20,000+ views; "expected" is the same channel's own hit rate with the video left out (so a channel that always writes
questions does not make questions look good). For each title feature the report gives the rate of hits against
expected with the feature and without it, the chance the gap is luck, the same gap in each half of the period, and
the gap again with the feature's biggest channel removed.

Three populations: every channel in the pool; channels under 100,000 subscribers; and the no-filming channels like
ours (research/channels-like-ours.txt, optional).

The bar, set before looking: luck under 0.01, the same sign in both halves, and still the same sign with the biggest
channel removed. About forty features are tested, so two or three will pass 0.05 by chance alone; that is why the
bar is 0.01 and why "passes" still means "worth using as a tie-break", not "proven".

No API calls.
"""
import collections
import csv
import datetime as dt
import math
import re
import sys
from pathlib import Path

import settings
import topic_radar as tr
import yt

NUM = re.compile(r"[$£€]\s?\d|\d[\d,.]*\s?(%|k\b|m\b|bn\b|billion|million|trillion)|\b\d{2,}\b", re.I)
MONEY = re.compile(r"[$£€]\s?\d", re.I)
BIG = re.compile(r"\b(billion|trillion)\b|\d\s?(bn|tn|t)\b", re.I)
NAME = re.compile(r"\b(nvidia|openai|anthropic|apple|amazon|tesla|google|microsoft|meta|palantir|musk|trump|buffett|huang|altman|bezos|dalio|burry|china|russia|india|japan|uk|britain|"
                  r"canada|america|europe|germany|france|fed|blackrock|walmart|costco|boeing|bitcoin|gold|silver)\b", re.I)
THREAT = re.compile(r"\b(collaps\w*|crash\w*|crisis|broke|bankrupt\w*|dying|dead|death|destroy\w*|trap\w*|scam\w*|lie[sd]?|lying|warning|worse|worst|screwed|disaster|doom\w*|nightmare|"
                    r"fail\w*|kill\w*|bubble|panic|fraud|ruin\w*|danger\w*|terrif\w*|scar[ey]\w*|problem|threat|risk\w*|los[est]\w*)\b", re.I)
ABSOLUTE = re.compile(r"\b(nobody|no one|everyone|everybody|every|never|always|nothing|everything|all|none|only|most|biggest|largest|richest|poorest)\b", re.I)
REVEAL = re.compile(r"\b(secret\w*|truth|real|really|actually|hidden|exposed|quietly|nobody (is )?(talks?|talking)|they don'?t want|what they)\b", re.I)
PREDICT = re.compile(r"\b(about to|will|is coming|are coming|what happens next|next|soon|prediction|forecast|by 20\d\d|in 20\d\d)\b", re.I)

FEATURES = [
    ("question", "ends with or contains a question mark", lambda t: "?" in t),
    ("why", "starts with Why", lambda t: bool(re.match(r"\s*why\b", t, re.I))),
    ("how", "starts with How", lambda t: bool(re.match(r"\s*how\b", t, re.I))),
    ("what_who", "starts with What, Who, Which or Where", lambda t: bool(re.match(r"\s*(what|who|which|where)\b", t, re.I))),
    ("if", "starts with If (a puzzle: 'If X, who/why Y?')", lambda t: bool(re.match(r"\s*if\b", t, re.I))),
    ("the", "starts with The", lambda t: bool(re.match(r"\s*the\b", t, re.I))),
    ("first_person", "first person (I, my, we, our)", lambda t: bool(re.search(r"\b(i|i'm|i've|my|we|our)\b", t, re.I))),
    ("you", "addresses the viewer (you, your)", lambda t: bool(re.search(r"\b(you|your|you're)\b", t, re.I))),
    ("figure", "has a figure", lambda t: bool(NUM.search(t))),
    ("money", "has a money figure ($, £, €)", lambda t: bool(MONEY.search(t))),
    ("big_money", "has billion or trillion", lambda t: bool(BIG.search(t))),
    ("percent", "has a percentage", lambda t: "%" in t or bool(re.search(r"\bper ?cent\b", t, re.I))),
    ("year", "names a year (19xx or 20xx)", lambda t: bool(re.search(r"\b(19|20)\d\d\b", t))),
    ("starts_number", "starts with a number (a list or a figure first)", lambda t: bool(re.match(r"\s*[$£€]?\d", t))),
    ("name", "names a company, person or country", lambda t: bool(NAME.search(t))),
    ("threat", "a threat or loss word (crash, collapse, broke, trap...)", lambda t: bool(THREAT.search(t))),
    ("absolute", "an absolute (nobody, everyone, never, every, only...)", lambda t: bool(ABSOLUTE.search(t))),
    ("reveal", "a reveal word (truth, real, actually, secret, quietly...)", lambda t: bool(REVEAL.search(t))),
    ("predict", "a prediction (about to, will, coming, next, by 20xx)", lambda t: bool(PREDICT.search(t))),
    ("news", "a news word (just, breaking, today, officially...)", lambda t: bool(tr.NEWS.search(t))),
    ("explained", "says explained or explains", lambda t: bool(re.search(r"\bexplain(ed|s)?\b", t, re.I))),
    ("like5", "explained like you're 5 (or similar)", lambda t: bool(re.search(r"like (you'?re|i'?m|a) (5|five|\d+)", t, re.I))),
    ("heres", "here's why / here's what / this is why", lambda t: bool(re.search(r"\b(here'?s|this is) (why|what|how|who)\b", t, re.I))),
    ("versus", "a head-to-head (vs, versus)", lambda t: bool(re.search(r"\bvs\.?\b|\bversus\b", t, re.I))),
    ("brackets", "has a bracketed aside", lambda t: bool(re.search(r"\([^)]{2,}\)|\[[^\]]{2,}\]", t))),
    ("colon", "has a colon or a dash break", lambda t: bool(re.search(r":| [-–—|] ", t))),
    ("ellipsis", "has an ellipsis", lambda t: "..." in t or "…" in t),
    ("two_sentences", "two sentences (a full stop or question mark mid-title)", lambda t: bool(re.search(r"[.?!]\s+\S", t.strip().rstrip(".?!")))),
    ("caps_word", "a word in capitals (4+ letters)", lambda t: bool(re.search(r"\b[A-Z]{4,}\b", t))),
    ("all_caps", "mostly capitals", lambda t: sum(c.isupper() for c in t) > 0.6 * max(1, sum(c.isalpha() for c in t))),
    ("quote", "has a quotation", lambda t: bool(re.search(r"[\"“”]", t))),
    ("hashtag_emoji", "has a hashtag or an emoji", lambda t: "#" in t or bool(re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", t))),
    ("negation", "a negation (not, isn't, can't, won't, no longer, stop)", lambda t: bool(re.search(r"\b(not|isn'?t|aren'?t|can'?t|won'?t|don'?t|doesn'?t|no longer|stop)\b", t, re.I))),
    ("mistake", "wrong / mistake / myth", lambda t: bool(re.search(r"\b(wrong|mistakes?|myths?|misunderst\w+|lied)\b", t, re.I))),
]
LENGTHS = [("up to 40 characters", 0, 40), ("41 to 55", 41, 55), ("56 to 70", 56, 70), ("71 to 100", 71, 100)]
WORDS = [("up to 6 words", 0, 6), ("7 to 9", 7, 9), ("10 to 12", 10, 12), ("13 or more", 13, 99)]


def lift(g) -> tuple:
    b, e = sum(r["b"] for r in g), sum(r["e"] for r in g)
    return (b / e if e else float("nan")), b, e, len(g)


def se(g) -> float:
    e = sum(r["e"] for r in g)
    return math.sqrt(sum(r["e"] * (1 - r["e"]) for r in g)) / e if e else float("nan")


def luck(a, b) -> float:
    """Two-sided chance that the gap in lift between two groups is noise (normal approximation; groups are large)."""
    if len(a) < 30 or len(b) < 30:
        return float("nan")
    z = (lift(a)[0] - lift(b)[0]) / math.sqrt(se(a) ** 2 + se(b) ** 2)
    return math.erfc(abs(z) / math.sqrt(2))


def test(rows, has) -> dict:
    a, b = [r for r in rows if has(r)], [r for r in rows if not has(r)]
    if len(a) < 30 or len(b) < 30:
        return {"n": len(a)}
    mid = sorted(r["d"] for r in rows)[len(rows) // 2]
    halves = []
    for part in ([r for r in rows if r["d"] < mid], [r for r in rows if r["d"] >= mid]):
        x, y = [r for r in part if has(r)], [r for r in part if not has(r)]
        halves.append(lift(x)[0] - lift(y)[0] if x and y else float("nan"))
    top = collections.Counter(r["channel_id"] for r in a).most_common(1)[0]
    rest = [r for r in rows if r["channel_id"] != top[0]]
    x, y = [r for r in rest if has(r)], [r for r in rest if not has(r)]
    la, lb = lift(a), lift(b)
    gap = la[0] - lb[0]
    ok = luck(a, b) < 0.01 and all(h == h and h * gap > 0 for h in halves) and bool(x) and (lift(x)[0] - lift(y)[0]) * gap > 0
    return {"n": len(a), "with": la, "without": lb, "gap": gap, "luck": luck(a, b), "halves": halves, "channels": len({r["channel_id"] for r in a}),
            "top_share": top[1] / len(a), "gap_without_top": lift(x)[0] - lift(y)[0] if x and y else float("nan"), "passes": ok}


def table(rows, L, heading) -> list[tuple]:
    L += [f"### {heading}", "", f"{len(rows):,} videos, {sum(r['b'] for r in rows):,} hits, overall rate against expected {lift(rows)[0]:.2f}.", "",
          "| Feature | Videos | Channels | With it | Without it | Gap | Luck | Each half | Gap without its biggest channel | Passes |", "|---|---|---|---|---|---|---|---|---|---|"]
    out = []
    for key, label, fn in FEATURES:
        t = test(rows, lambda r, fn=fn: fn(r["title"]))
        if "gap" not in t:
            L.append(f"| {label} | {t['n']} | | too few | | | | | | |")
            continue
        out.append((key, label, t))
    for key, label, t in sorted(out, key=lambda x: -abs(x[2]["gap"])):
        L.append(f"| {label} | {t['n']:,} | {t['channels']} | {t['with'][0]:.2f} ({t['with'][1]} vs {t['with'][2]:.0f}) | {t['without'][0]:.2f} | {t['gap']:+.2f} | {t['luck']:.3f} | "
                 f"{t['halves'][0]:+.2f} / {t['halves'][1]:+.2f} | {t['gap_without_top']:+.2f} (it has {t['top_share']:.0%}) | {'yes' if t['passes'] else ''} |")
    L.append("")
    return out


def bins(rows, L, heading, cuts, value) -> None:
    L += [f"**{heading}**", "", "| Band | Videos | Hits vs expected | Rate |", "|---|---|---|---|"]
    for name, lo, hi in cuts:
        g = [r for r in rows if lo <= value(r) <= hi]
        if g:
            l, b, e, n = lift(g)
            L.append(f"| {name} | {n:,} | {b} vs {e:.0f} | {l:.2f} ±{2 * se(g):.2f} |")
    L.append("")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files = sorted((yt.ROOT / "research" / "history").glob("year-history-*.csv"))
    if len(sys.argv) < 2 and not files:
        raise SystemExit("No year-history file: run python scripts/niche_history.py --days 365 --uploads 500 --name year-history")
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else files[-1]
    today = dt.date.today()
    H = [r for r in tr.load(path, today) if not r["young"]]
    like_ours = settings.like_ours()
    pops = [("Every channel in the pool", H), ("Channels under 100,000 subscribers", [r for r in H if r["s"] < 100_000]),
            ("No-filming channels like ours", [r for r in H if r["channel"] in like_ours])]
    L = [f"# Title test, {today}", "",
         f"History: `{path.name}`, {len(H):,} videos a week old or more from {len({r['channel_id'] for r in H})} channels, {min(r['d'] for r in H)} to {max(r['d'] for r in H)}.", "",
         "A hit is 3 times the channel's neighbouring uploads and 20,000+ views. \"Rate\" is hits divided by what the same channels' other videos would predict: 1.00 is the channel's normal. "
         "\"Luck\" is the chance a gap this size is noise. \"Passes\" needs luck under 0.01, the same sign in both halves of the period, and the same sign with the feature's biggest channel removed. "
         "About forty features are tested in each table, so expect two or three to dip under 0.05 by chance.", ""]
    results = {}
    for name, rows in pops:
        results[name] = table(rows, L, name)
        bins(rows, L, "Title length in characters", LENGTHS, lambda r: len(r["title"]))
        bins(rows, L, "Title length in words", WORDS, lambda r: len(r["title"].split()))
    L += ["## What passes in every population", ""]
    keys = [set(k for k, _, t in res if t["passes"]) for res in results.values()]
    both = set.intersection(*keys) if keys else set()
    signs = {k: [t["gap"] for res in results.values() for kk, _, t in res if kk == k] for k, _, _ in FEATURES}
    for k, label, _ in FEATURES:
        if k in both:
            L.append(f"- **{label}**: gaps {', '.join(f'{g:+.2f}' for g in signs[k])}")
    if not both:
        L.append("- Nothing passes in all three.")
    L += ["", "## What passes in the whole pool and keeps its sign in the other two", ""]
    first = next(iter(results.values()))
    any_ = False
    for k, label, t in first:
        if t["passes"] and all(g * t["gap"] > 0 for g in signs[k]) and len(signs[k]) == len(results):
            any_ = True
            L.append(f"- **{label}**: gaps {', '.join(f'{g:+.2f}' for g in signs[k])}")
    if not any_:
        L.append("- Nothing.")
    out = yt.ROOT / "research" / "history" / f"title-test-{today}.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"-> {out.relative_to(yt.ROOT).as_posix()}")


if __name__ == "__main__":
    main()
