"""Turns what the user typed (YouTube link or playlist, Spotify link, song name) into YouTube videos. Downloads come only from YouTube."""
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import yt_dlp

BIN = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "bin"  # ffmpeg.exe and node.exe travel with the app
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
YT_RE = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/|live/)|youtu\.be/)([\w-]{11})")
SP_RE = re.compile(r"open\.spotify\.com/(?:intl-\w+/)?(track|playlist|album)/([A-Za-z0-9]+)")
BAD_WORDS = ("lyric", "lyrics", "audio", "live", "cover", "reaction", "karaoke", "8d", "sped up", "slowed", "nightcore",
             "instrumental", "remix", "tutorial", "behind the scenes", "making of", "teaser", "trailer", "fan made", "fanmade",
             "visualizer", "visualiser", "dance practice", "choreography", "acoustic", "piano")


def ydl(**extra):
    return yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noprogress": True, "ffmpeg_location": str(BIN),
                             "js_runtimes": {"node": {"path": str(BIN / "node.exe")}}, "socket_timeout": 30, **extra})


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def spotify_tracks(kind, sid):
    """[{title, artist}] from Spotify's public embed page (no account or key needed)."""
    page = _get(f"https://open.spotify.com/embed/{kind}/{sid}")
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)
    out = []
    if m:
        d = json.loads(m.group(1))
        ent = (((d.get("props") or {}).get("pageProps") or {}).get("state") or {}).get("data", {}).get("entity", {})
        if kind == "track":
            artists = ", ".join(a.get("name", "") for a in ent.get("artists") or []) or ent.get("subtitle", "")
            out.append({"title": ent.get("name") or ent.get("title"), "artist": artists})
        else:
            for t in ent.get("trackList") or []:
                out.append({"title": t.get("title"), "artist": (t.get("subtitle") or "").replace("\xa0", " ")})
    out = [t for t in out if t.get("title")]
    if not out:  # fallback: oEmbed gives at least the title
        j = json.loads(_get("https://open.spotify.com/oembed?url=" + urllib.parse.quote(f"https://open.spotify.com/{kind}/{sid}")))
        out = [{"title": j["title"], "artist": ""}] if j.get("title") else []
    return out


def search(q, n=10):
    with ydl(extract_flat="in_playlist", skip_download=True) as y:
        r = y.extract_info(f"ytsearch{n}:{q}", download=False)
    return [{"id": e["id"], "title": e.get("title") or "", "channel": e.get("channel") or e.get("uploader") or "",
             "duration": e.get("duration"), "views": e.get("view_count"), "verified": bool(e.get("channel_is_verified"))}
            for e in r.get("entries") or [] if e and e.get("id")]


def _norm(s):
    return re.sub(r"[^\w]+", " ", (s or "").lower()).strip()


def score(c, artist, title):
    t, ch = _norm(c["title"]), _norm(c["channel"])
    a = _norm(artist)
    sc = 0.0
    if title and _norm(title) in t:
        sc += 3
    if a:
        first = a.split(" ")[0]
        if a in ch or ch.replace("vevo", "").strip() in a.replace(" ", "") or first in ch:
            sc += 4
        if a in t:
            sc += 1
    if "vevo" in ch:
        sc += 3
    if "official music video" in t or "official video" in t:
        sc += 3
    elif "official" in t:
        sc += 1.5
    if c.get("verified"):
        sc += 1.5
    for w in BAD_WORDS:
        if w in t and w not in _norm(title):
            sc -= 4
    d = c.get("duration") or 0
    if d and (d < 90 or d > 900):
        sc -= 3
    return sc + min(2.0, (c.get("views") or 0) / 50_000_000)


def available(vid):
    try:
        with ydl(skip_download=True) as y:
            y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False, process=False)
        return True
    except Exception:
        return False


def find_clip(query):
    """Best YouTube match for "Artist - Song" or a plain name: the official clip when it exists."""
    artist, title = split_artist_title(query)
    cands = search(f"{query} official music video", 12)
    if artist:
        cands += [c for c in search(f"{artist} {title}", 6) if c["id"] not in {x["id"] for x in cands}]
    ranked = sorted(cands, key=lambda c: score(c, artist, title), reverse=True)
    return next((c for c in ranked[:6] if available(c["id"])), None)


def check(item):
    """The video an item stands for, with the resolutions it really has, highest first: [{res, label}]."""
    if not item.get("id"):
        c = find_clip(item["query"])
        if not c:
            raise ValueError("Δεν βρέθηκε στο YouTube.")
        item = {"id": c["id"], "title": c["title"]}
    with ydl(skip_download=True) as y:
        i = y.extract_info(f"https://www.youtube.com/watch?v={item['id']}", download=False)
    return {"id": item["id"], "title": i.get("title") or item["title"]}, qualities(i.get("formats") or [])


def qualities(formats):
    best = {}
    for f in formats:
        if f.get("vcodec") not in (None, "none") and f.get("width") and f.get("height"):
            res = min(f["width"], f["height"])  # a vertical 1080x1920 video is 1080p, the same way yt-dlp counts it
            best[res] = max(best.get(res, 0), round(f.get("fps") or 0))
    return [{"res": r, "label": f"{r}p" + (f" {fps}fps" if fps > 30 else "")} for r, fps in sorted(best.items(), reverse=True)]


def split_artist_title(s):
    s = html.unescape(s or "")
    for sep in (" - ", " – ", " — ", " | "):
        if sep in s:
            a, t = s.split(sep, 1)
            return a.strip(), t.strip()
    return "", s.strip()


def find_items(text):
    """[{id, title}] for YouTube links, [{query, title}] for names and Spotify (looked up on YouTube when their turn comes)."""
    text = (text or "").strip()
    m = re.search(r"[?&]list=([\w-]+)", text)
    if m and "youtu" in text and not m.group(1).startswith("RD"):
        with ydl(extract_flat="in_playlist", skip_download=True) as y:
            r = y.extract_info(f"https://www.youtube.com/playlist?list={m.group(1)}", download=False)
        return [{"id": e["id"], "title": e.get("title") or e["id"]} for e in r.get("entries") or [] if e and e.get("id")]
    m = YT_RE.search(text)
    if m:
        return [{"id": m.group(1), "title": m.group(1)}]
    m = SP_RE.search(text)
    if m:
        qs = [f"{t['artist'].split(',')[0].strip()} - {t['title']}".removeprefix(" - ") for t in spotify_tracks(*m.groups())]
        return [{"query": q, "title": q} for q in qs]
    if re.match(r"https?://", text):
        raise ValueError("Δέχομαι μόνο link από YouTube ή Spotify, ή όνομα τραγουδιού.")
    return [{"query": text, "title": text}] if text else []
