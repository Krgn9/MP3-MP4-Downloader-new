"""Download queue: one at a time, survives closing the app."""
import json
import os
import queue
import sys
import threading
import time
import uuid
from pathlib import Path

import sources

# Portable: the downloads and the list live next to the .exe.
HOME = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
DL_DIR = HOME / "Λήψεις"
STATE = HOME / "data" / "downloads.json"
_q = queue.Queue()
_lock = threading.Lock()
DL = {}


def _save():
    with _lock:
        STATE.parent.mkdir(exist_ok=True)
        tmp = STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps(items(), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, STATE)


def items():
    return sorted(list(DL.values()), key=lambda d: -d["created"])


def add(item, fmt, res=None):
    d = {"id": uuid.uuid4().hex[:10], "video_id": item.get("id"), "query": item.get("query"), "fmt": fmt, "res": res, "title": item["title"],
         "state": "queued", "progress": 0.0, "file": None, "error": None, "created": time.time()}
    DL[d["id"]] = d
    _q.put(d["id"])


def delete(did, delete_file=False):
    d = DL.pop(did, None)
    if d and delete_file and d.get("file"):
        (DL_DIR / d["file"]).unlink(missing_ok=True)
    _save()


def options(fmt, res=None):
    """res: the chosen resolution, None for the highest. A video that lacks it gives the closest lower one."""
    if fmt == "mp3":
        return dict(format="bestaudio/best", writethumbnail=True,
                    postprocessors=[{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"},
                                    {"key": "FFmpegMetadata"}, {"key": "EmbedThumbnail"}])
    return dict(format="bv*+ba/b", format_sort=[f"res:{res}" if res else "res", "fps", "ext:mp4:m4a"], merge_output_format="mp4")


def _run(d):
    if not d["video_id"]:
        c = sources.find_clip(d["query"])
        if not c:
            raise RuntimeError("Δεν βρέθηκε στο YouTube")
        d["video_id"], d["title"] = c["id"], c["title"]

    def hook(x):
        if d["id"] not in DL:
            raise sources.yt_dlp.utils.DownloadCancelled("removed from the list")
        d["title"] = x.get("info_dict", {}).get("title") or d["title"]
        tot = x.get("total_bytes") or x.get("total_bytes_estimate") or 0
        if tot and x.get("status") == "downloading":
            d["progress"] = round(min(0.99, x.get("downloaded_bytes", 0) / tot), 3)

    DL_DIR.mkdir(exist_ok=True)
    size = " %(resolution)s" if d["fmt"] == "mp4" else ""  # two qualities of one video must not overwrite each other
    with sources.ydl(outtmpl=str(DL_DIR / f"%(title).120B [%(id)s]{size}.%(ext)s"), progress_hooks=[hook], overwrites=True,
                     retries=5, fragment_retries=5, **options(d["fmt"], d.get("res"))) as y:
        info = y.extract_info(f"https://www.youtube.com/watch?v={d['video_id']}", download=True)
    d["title"] = info.get("title") or d["title"]
    d["file"] = Path(info["requested_downloads"][0]["filepath"]).name
    d["height"] = min(info.get("width") or 0, info.get("height") or 0) if d["fmt"] == "mp4" else None


def clean(vid):
    """Half files of a cancelled download: "... [id] 1920x1080.f401.mp4.part". Finished files stay."""
    for pat in (f"*[[]{vid}[]]*.part*", f"*[[]{vid}[]]*.f[0-9]*"):
        for p in DL_DIR.glob(pat):
            p.unlink(missing_ok=True)


def _worker():
    while True:
        d = DL.get(_q.get())
        if not d:
            continue
        d["state"] = "running"
        try:
            _run(d)
            d["state"], d["progress"] = "done", 1.0
        except Exception as e:
            d["state"], d["error"] = "error", str(e)[:300]
            if d["id"] not in DL and d["video_id"]:
                clean(d["video_id"])
        _save()


def start():
    try:
        saved = json.loads(STATE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        saved = []
    except ValueError:  # unreadable list: keep it aside, the media files are untouched
        os.replace(STATE, STATE.with_suffix(".bad"))
        saved = []
    for d in reversed(saved[:200]):
        DL[d["id"]] = d
        if d["state"] in ("queued", "running"):
            d.update(state="queued", progress=0.0)
            _q.put(d["id"])
    threading.Thread(target=_worker, daemon=True).start()
