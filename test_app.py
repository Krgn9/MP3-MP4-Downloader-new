"""python test_app.py  (no network)"""
import tempfile
from pathlib import Path

import downloads
import sources

vid = "suAR1PYFNYA"
for u in (f"https://www.youtube.com/watch?v={vid}", f"https://www.youtube.com/watch?app=desktop&v={vid}&t=3", f"https://youtu.be/{vid}?si=x",
          f"https://www.youtube.com/shorts/{vid}", f"https://music.youtube.com/watch?v={vid}", f"https://www.youtube.com/watch?v={vid}&list=RD{vid}"):
    assert sources.find_items(u)[0]["id"] == vid, u

sources.spotify_tracks = lambda kind, sid: [{"artist": "Dua Lipa, X", "title": "Houdini"}, {"artist": "", "title": "Solo"}]
assert [i["query"] for i in sources.find_items("https://open.spotify.com/intl-gr/album/abc123")] == ["Dua Lipa - Houdini", "Solo"]
assert sources.find_items("Dua Lipa Houdini") == [{"query": "Dua Lipa Houdini", "title": "Dua Lipa Houdini"}]
assert sources.find_items("  ") == []
try:
    sources.find_items("https://vimeo.com/1")
    raise SystemExit("other sites must be refused")
except ValueError:
    pass

v = {"vcodec": "av01", "fps": 60}
assert sources.qualities([{"vcodec": "none", "width": 1, "height": 1}, {**v, "width": 1920, "height": 1080, "fps": 30}, {**v, "width": 1080, "height": 1920},
                          {**v, "width": 640, "height": 360, "fps": 25}]) == [{"res": 1080, "label": "1080p 60fps"}, {"res": 360, "label": "360p"}]
assert downloads.options("mp4")["format_sort"][0] == "res" and downloads.options("mp4", 720)["format_sort"][0] == "res:720"

clip = {"title": "Dua Lipa - Houdini (Official Music Video)", "channel": "Dua Lipa", "duration": 190}
cover = {"title": "Houdini - Dua Lipa (Cover)", "channel": "Someone", "duration": 190}
assert sources.score(clip, "Dua Lipa", "Houdini") > sources.score(cover, "Dua Lipa", "Houdini")

with tempfile.TemporaryDirectory() as t:  # the list survives a restart, an unfinished download goes back in the queue
    downloads.HOME, downloads.DL_DIR, downloads.STATE = Path(t), Path(t) / "dl", Path(t) / "data" / "downloads.json"
    downloads._worker = lambda: None
    downloads.add({"id": vid, "title": "x"}, "mp4")
    downloads.items()[0]["state"] = "running"
    downloads._save()
    downloads.DL.clear()
    downloads._q.get()
    downloads.start()
    did = downloads.items()[0]["id"]
    assert downloads.DL[did]["state"] == "queued" and downloads._q.get() == did
    downloads.DL_DIR.mkdir()
    f = downloads.DL_DIR / "a.mp4"
    f.touch()
    downloads.DL[did]["file"] = "a.mp4"
    downloads.delete(did, True)
    assert not f.exists() and not downloads.items()
    names = [f"a [{vid}] 1920x1080.mp4", f"a [{vid}].mp3", f"a [{vid}] 1x1.f401.mp4.part", f"a [{vid}] 1x1.f401.mp4", f"a [{vid}].webm.part", "b [other].part"]
    for n in names:
        (downloads.DL_DIR / n).touch()
    downloads.clean(vid)
    assert {p.name for p in downloads.DL_DIR.iterdir()} == {names[0], names[1], names[5]}
print("ok")
