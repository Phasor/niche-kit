"""Shared by the niche scripts: the niche's name, a Latin-script test, and title words reduced to subject terms.

The word lists were built on money-and-economy titles. Words that mean the same thing in your niche go in
niche.json under "same_words" (for example "wi-fi": "wifi").
"""
import re

import settings

HOME = settings.NICHE

STOP = set("""a an the and or but if so of in on at to for from by with without about into over under after before than then
as is are was were be been being am do does did done has have had having will would could should can may might must
it its this that these those there here what which who whom whose when where why how i you he she we they me him her us
them my your his our their mine yours not no nor yes all any both each few more most other some such only own same too
very just now ever never always again also still even much many one two three four five six seven eight nine ten
actually really literally simply explained explains explain explaining understand understanding truth real reason reasons
everyone everybody nobody anyone someone thing things way ways new old big bigger biggest small best worst good bad
video part full story stories guide beginner beginners minutes minute min mins year years month months day days week
today tomorrow happen happens happened happening happens going get gets getting got make makes making made know knows
means mean work works working need needs want wants look looks like inside behind every works vs versus per
2024 2025 2026 2027 2028 here's heres what's whats don't dont doesn't doesnt can't cant won't wont isn't isnt it's
you're youre they're theyre i'm im let lets let's us""".split())
# words that are packaging, not subjects: they say how a title is pitched, not what the video is about
STOP |= set("""top something shock shocking shocked lost lose losing breaking break broke broken started start starting high higher
low lower hard harder off take takes taking took stop stops stopped everything financial finance global deal explode exploding
exploded year-old billion million trillion money world people time change changes changing changed come comes coming came say
says said tell tells told warn warns warning warned finally huge massive insane worse worst next first last end ends ending
begin begins begun hit hits face faces facing go goes gone quietly secret secretly plan plans move moves moving future problem
wrong right already rich richer poor poorer january february march april may june july august september october november
december monday tuesday wednesday thursday friday saturday sunday economist economists expert experts professor analyst
live update updates news report reports interview podcast episode ep official full-year crisis collapse collapsing collapsed
crash crashing crashed dead dying die dies killed kill kills destroy destroyed destroying over under about why how who what
happen wtf nobody everyone become becomes became becoming keep keeps kept leave leaves left turn turns turned use uses used
using show shows showed shown reveal reveals revealed exposed expose inside true false fake lie lies lying mistake mistakes
never ever must should stay buy buying sell selling sold pay pays paying paid win wins won winning fall falls falling fell
rise rises rising rose drop drops dropped surge surges surging soar soars record again worth average normal number numbers
simple simply easy quick fast faster slow biggest larger largest most least more less than much many few little lot lots
plus minus above below near far long short term really actual major minor entire whole half quarter percent trap traps
great greater greatest good better bad terrible scary scared afraid fear fears panic panics panicking alert emergency
impossible possible insane crazy wild strange weird brutal dark hidden hide hides hiding silent silently open opens closed
close closing shut cut cuts cutting ban bans banned banning call calls called announce announces announced announcement
confirm confirms confirmed sign signs signed launch launches launched hand hands back front side new latest""".split())
ALIAS = {"US": "america", "U.S.": "america", "U.S": "america", "USA": "america", "UK": "britain", "U.K.": "britain",
         "A.I.": "ai", "AI": "ai", "Fed": "fed", "FED": "fed"}
SAME = {"american": "america", "americans": "america", "british": "britain", "brits": "britain", "chinese": "china",
        "housing": "house", "houses": "house", "homes": "home", "banks": "bank", "taxes": "tax", "stocks": "stock",
        "dollars": "dollar", "billionaires": "billionaire", "millionaires": "millionaire", "tariffs": "tariff",
        "economies": "economy", "economic": "economy", "retirement": "retire", "retiring": "retire",
        "pensions": "pension", "mortgages": "mortgage", "prices": "price", "rates": "rate", "jobs": "job"}
SAME.update({k.lower(): v.lower() for k, v in settings.S.get("same_words", {}).items()})


def latin(title: str) -> bool:
    return sum(1 for ch in title if ord(ch) < 128) / max(1, len(title)) > 0.85


def tokens(title: str) -> list[str]:
    out = []
    for raw in re.findall(r"[A-Za-z][A-Za-z.'’&-]*[A-Za-z]|[A-Za-z]", title):
        if raw in ALIAS:
            out.append(ALIAS[raw])
            continue
        w = raw.lower().replace("’", "'")
        w = re.sub(r"'s$", "", w).strip(".'-")
        w = SAME.get(w, w)
        if len(w) < 2 or w in STOP:
            out.append("")      # keeps two-word phrases from bridging a dropped word
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
            w = w[:-1]
        out.append(SAME.get(w, w))
    return out


def terms(title: str) -> set[str]:
    t = tokens(title)
    one = {w for w in t if w}
    two = {f"{a} {b}" for a, b in zip(t, t[1:]) if a and b}
    return one | two
