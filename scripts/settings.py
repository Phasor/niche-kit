"""The kit's settings. One folder is one niche: niche.json at the top of the repo describes it.

Every script reads the niche's name, the channel it is for and the income target from here, so nothing about a
niche is written into the code.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "niche.json"

if not PATH.exists():
    raise SystemExit("niche.json is missing. Copy niche.example.json to niche.json and fill it in (see README.md).")
S = json.loads(PATH.read_text(encoding="utf-8"))
NICHE = S["niche"]
CHANNEL = S["channel"]
INCOME = S.get("income", {})
CRAWL = ROOT / "research" / "crawl"
HISTORY = ROOT / "research" / "history"


def like_ours() -> set:
    """Channel names made the way this channel will be made (research/channels-like-ours.txt, one a line). Optional."""
    p = ROOT / "research" / "channels-like-ours.txt"
    if not p.exists():
        return set()
    return {l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")}
