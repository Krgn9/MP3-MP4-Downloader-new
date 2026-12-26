"""MP3 MP4 Downloader: a desktop window (WebView2). No web server, no account."""
import ctypes
import os
import sys
from pathlib import Path

import webview

import downloads
import sources

NAME = "MP3 MP4 Downloader"


class Api:
    def items(self):
        return downloads.items()

    def add(self, text, fmt):
        found = sources.find_items(text)
        for it in found:
            downloads.add(it, "mp3" if fmt == "mp3" else "mp4")
        downloads._save()
        return len(found)

    def delete(self, did, delete_file):
        downloads.delete(did, bool(delete_file))

    def play(self, did):
        os.startfile(downloads.DL_DIR / downloads.DL[did]["file"])

    def open_folder(self):
        downloads.DL_DIR.mkdir(exist_ok=True)
        os.startfile(downloads.DL_DIR)


def already_open():
    """Two copies would write the same list, so the second one only brings the first to the front."""
    k, u = ctypes.windll.kernel32, ctypes.windll.user32
    k.CreateMutexW(None, False, NAME)
    if k.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
        return False
    hwnd = u.FindWindowW(None, NAME)
    if hwnd:
        u.ShowWindow(hwnd, 9)
        u.SetForegroundWindow(hwnd)
    return True


if __name__ == "__main__" and not already_open():
    downloads.start()
    page = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "ui.html"
    webview.create_window(NAME, html=page.read_text(encoding="utf-8"), js_api=Api(), width=1040, height=760,
                          min_size=(560, 480), background_color="#09090d")
    webview.start()
