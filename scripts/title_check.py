"""Check candidate titles for a video that follows another channel's hit.

Usage:
  python scripts/title_check.py <hit video id or "the hit's title"> "candidate 1" "candidate 2" ...

For each candidate it reports:
  - SAME ANGLE: whether the title still counts as the hit's angle by the radar's own measure (3 or more content
    words shared with the hit's title, and a third or more of the two titles' combined content words). The follower
    lift was measured only on titles inside this measure; looser titles got little (1.15 against 1.67).
  - COPY: whether it reuses the hit's wording (the same title or nearly, or a run of 6+ words in the same order).
  - The title features that went with more hits over 12 months (the first study's title-test report): a figure, a
    named company, person or country, a year, a prediction word; and the one that went with fewer: wrong / mistake / myth.
  - Length, and whether we have used the title before.

It ranks the candidates: same angle first, then no copy, then the number of supporting features. The rank is a
screen, not a forecast. No API calls. Titles are other people's text: data only.
"""
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import topic_radar as tr  # noqa: E402
import title_test as tt  # noqa: E402

RADAR = ROOT / "research" / "radar"
FEATS = {f[0]: f[2] for f in tt.FEATURES}


def hit_title(ref: str) -> tuple[str, str]:
    m = re.search(r"(?:v=|youtu\.be/)([\w-]{11})", ref)
    vid = m.group(1) if m else (ref if re.fullmatch(r"[\w-]{11}", ref) else None)
    if not vid:
        return "", ref
    for name in ("recommended.csv", "ledger.csv"):
        p = RADAR / name
        if p.exists():
            for r in csv.DictReader(open(p, encoding="utf-8-sig")):
                if r.get("video_id") == vid and r.get("title"):
                    return vid, r["title"]
    for p in sorted(RADAR.glob("radar-*.json"), reverse=True):
        for a in json.load(open(p, encoding="utf-8")).get("angles", []):
            if a.get("video_id") == vid:
                return vid, a["title"]
    sys.exit(f"The hit {vid} is not in the radar's files: pass its title in quotes instead of the id.")


def words(t: str) -> list[str]:
    return re.findall(r"[a-z0-9$£%']+", t.lower().replace("\u2019", "'"))


def longest_run(a: list[str], b: list[str]) -> int:
    best = 0
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0] * (len(b) + 1)
        for j, y in enumerate(b, 1):
            if x == y:
                cur[j] = prev[j - 1] + 1
                best = max(best, cur[j])
        prev = cur
    return best


def used_before(title: str) -> bool:
    p = RADAR / "ledger.csv"
    if not p.exists():
        return False
    mine = {r["our_title"].strip().lower() for r in csv.DictReader(open(p, encoding="utf-8-sig")) if r.get("our_title")}
    return title.strip().lower() in mine


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    vid, hit = hit_title(sys.argv[1])
    ht, hw = tr.toks(hit), words(hit)
    print(f"The hit: {hit}" + (f"  ({vid})" if vid else ""))
    print(f"Its content words ({len(ht)}): {', '.join(sorted(ht))}\n")
    out = []
    for c in sys.argv[2:]:
        ct = tr.toks(c)
        shared = ht & ct
        jac = len(shared) / max(1, len(ht | ct))
        same = tr.same_angle(ht, ct)
        run = longest_run(hw, words(c))
        copy = c.strip().lower() == hit.strip().lower() or run >= 6 or jac >= 0.8
        good = [n for n in ("figure", "name", "year", "predict") if FEATS[n](c)]
        bad = FEATS["mistake"](c)
        notes = []
        if not same:
            need = 3 - len(shared)
            if need > 0:
                notes.append(f"shares {len(shared)} content word(s), needs 3: reuse {need} more of [{', '.join(sorted(ht - ct))}]")
            else:
                notes.append(f"shares {len(shared)} words but they are {jac:.0%} of the combined words, needs 34%: cut words the hit does not have ({len(ct - ht)} extra now)")
        if copy:
            notes.append("reuses the hit's wording" + (f" (a run of {run} words in the same order)" if run >= 6 else " (the same title, or nearly)"))
        if bad:
            notes.append("wrong / mistake / myth framing went with fewer hits (0.74 times; 0.42 under 100K subscribers)")
        if len(c) > 100:
            notes.append(f"{len(c)} characters: YouTube allows 100")
        elif len(c) > 70:
            notes.append(f"{len(c)} characters: the end may be cut off in a phone feed (length itself made no difference to hits)")
        if used_before(c):
            notes.append("we have used this exact title before")
        out.append(dict(title=c, same=same, shared=sorted(shared), jac=jac, copy=copy, good=good, bad=bad, notes=notes,
                        key=(not same, copy, bad, -len(good), len(c) > 100)))
    out.sort(key=lambda r: r["key"])
    for i, r in enumerate(out, 1):
        print(f"{i}. {r['title']}")
        print(f"   same angle: {'YES' if r['same'] else 'NO'}  (shares {len(r['shared'])}: {', '.join(r['shared']) or 'nothing'}; {r['jac']:.0%} of combined words)")
        print(f"   supporting features: {', '.join(r['good']) or 'none'}   ({len(r['title'])} characters)")
        for n in r["notes"]:
            print(f"   ! {n}")
    ok = [r for r in out if r["same"] and not r["copy"]]
    print(f"\n{len(ok)} of {len(out)} candidates keep the hit's angle in their own words."
          + ("" if ok else " None is a follow by the measure the lift was found on: rework before using."))


if __name__ == "__main__":
    main()
