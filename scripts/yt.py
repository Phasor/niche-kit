"""Shared YouTube Data API helpers and the outlier-multiplier maths.

Key: YOUTUBE_API_KEY from the environment or the .env file at the top of this repo (copy .env.example).
Quota: channel = 1 unit, each 50 uploads = 2 units. No search calls are made here.
"""
import http.client
import json
import os
import re
import statistics as st
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://www.googleapis.com/youtube/v3/"
SHORT_MAX = 180  # seconds; at or under this is treated as a Short and ignored
NEIGHBOURS = 10  # videos either side used as the baseline
used = 0


def api_key() -> str:
    if os.environ.get("YOUTUBE_API_KEY"):
        return os.environ["YOUTUBE_API_KEY"]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("YOUTUBE_API_KEY=") and line.split("=", 1)[1].strip().strip('"'):
                return line.split("=", 1)[1].strip().strip('"')
    sys.exit("No YOUTUBE_API_KEY found. Copy .env.example to .env and put your own key in it.")


def call(endpoint: str, **params) -> dict:
    global used
    params["key"] = api_key()
    url = API + endpoint + "?" + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                used += 1
                return json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:300].replace(params["key"], "<key>")
            if e.code >= 500 and attempt < 3:
                time.sleep(3 * (attempt + 1))
                continue
            raise RuntimeError(f"{endpoint} failed ({e.code}): {msg}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:  # network blip
            if attempt == 3:
                raise RuntimeError(f"{endpoint} failed after retries: {e}") from None
            time.sleep(3 * (attempt + 1))


def seconds(iso: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def videos(ids: list[str]) -> list[dict]:
    out = []
    for i in range(0, len(ids), 50):
        r = call("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]))
        for v in r.get("items", []):
            s = v.get("statistics", {})
            out.append({
                "id": v["id"],
                "title": v["snippet"]["title"],
                "published": v["snippet"]["publishedAt"][:10],
                "channel_id": v["snippet"]["channelId"],
                "channel": v["snippet"]["channelTitle"],
                "views": int(s.get("viewCount", 0)),
                "likes": int(s.get("likeCount", 0)),
                "comments": int(s.get("commentCount", 0)),
                "seconds": seconds(v["contentDetails"].get("duration")),
                "live": v["snippet"].get("liveBroadcastContent", "none") != "none",
            })
    return out


def channel(ref: str) -> dict:
    """ref: channel id (UC...), @handle, channel URL, or a video URL/id."""
    ref = ref.strip()
    m = re.search(r"(UC[\w-]{22})", ref)
    h = re.search(r"@([\w.-]+)", ref)
    if m:
        q = {"id": m.group(1)}
    elif h:
        q = {"forHandle": "@" + h.group(1)}
    else:
        v = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", ref) or re.fullmatch(r"([\w-]{11})", ref)
        if not v:
            raise ValueError(f"Can't read a channel from: {ref}")
        vs = videos([v.group(1)])
        if not vs:
            raise ValueError(f"Video not found: {ref}")
        q = {"id": vs[0]["channel_id"]}
    items = call("channels", part="snippet,statistics,contentDetails", **q).get("items", [])
    if not items:
        raise ValueError(f"Channel not found: {ref}")
    c = items[0]
    return {
        "id": c["id"],
        "title": c["snippet"]["title"],
        "created": c["snippet"]["publishedAt"][:10],
        "subs": int(c["statistics"].get("subscriberCount", 0)),
        "total_views": int(c["statistics"].get("viewCount", 0)),
        "video_count": int(c["statistics"].get("videoCount", 0)),
        "uploads": c["contentDetails"]["relatedPlaylists"]["uploads"],
    }


def uploads(playlist: str, limit: int = 200) -> list[dict]:
    ids, token = [], None
    while len(ids) < limit:
        p = {"part": "contentDetails", "playlistId": playlist, "maxResults": 50}
        if token:
            p["pageToken"] = token
        r = call("playlistItems", **p)
        ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        token = r.get("nextPageToken")
        if not token:
            break
    return videos(ids[:limit])


def score(vids: list[dict]) -> list[dict]:
    """Add multiplier (views / median of neighbouring uploads) and rarity to each long-form video.

    rarity = share of the channel's scored videos with a multiplier at least this high
    (0.02 means only 2% of its videos did this well).
    """
    long = sorted((v for v in vids if v["seconds"] > SHORT_MAX and not v["live"]),
                  key=lambda v: v["published"])
    for i, v in enumerate(long):
        near = long[max(0, i - NEIGHBOURS):i] + long[i + 1:i + 1 + NEIGHBOURS]
        base = st.median(x["views"] for x in near) if len(near) >= 4 else None
        v["baseline"] = base
        v["mult"] = round(v["views"] / base, 1) if base else None
    scored = [v for v in long if v["mult"] is not None]
    for v in scored:
        v["rarity"] = round(sum(1 for x in scored if x["mult"] >= v["mult"]) / len(scored), 3)
    return scored


def fmt(n) -> str:
    if n is None:
        return "?"
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= size:
            return f"{n / size:.1f}{unit}"
    return str(int(n))


def link(v: dict) -> str:
    title = v["title"].replace("|", "/").replace("[", "(").replace("]", ")")
    return f"[{title}](https://www.youtube.com/watch?v={v['id']})"


def excluded(niche: str) -> tuple[set, set]:
    """Channel names left out by hand: (out of the channel table, out of the map too). See research/crawl/exclude-<niche>.txt."""
    p = ROOT / "research" / "crawl" / f"exclude-{niche}.txt"
    table, everything = set(), set()
    if p.exists():
        for l in p.read_text(encoding="utf-8").splitlines():
            kind, _, name = l.partition(":")
            if kind.strip() == "all":
                everything.add(name.strip())
            if kind.strip() in ("all", "table"):
                table.add(name.strip())
    return table, everything
