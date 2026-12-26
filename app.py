"""MP3 MP4 Downloader: a desktop window (WebView2). No web server, no account."""
import ctypes
import os
import sys
from pathlib import Path

import webview

import downloads
import sources

NAME = "MP3 MP4 Downloader"
MENU = {"undo", "redo", "cut", "copy", "paste", "selectAll"}


class Api:
    def items(self):
        return downloads.items()

    def check(self, text, fmt):
        """What the text stands for. One MP4 comes with its own qualities; a list is looked up song by song later."""
        found = sources.find_items(text)
        if fmt == "mp4" and len(found) == 1:
            item, qualities = sources.check(found[0])
            return {"items": [item], "qualities": qualities}
        return {"items": found, "qualities": []}

    def add(self, items, fmt, res):
        for it in items:
            downloads.add(it, "mp3" if fmt == "mp3" else "mp4", int(res) if res else None)
        downloads._save()

    def delete(self, did, delete_file):
        downloads.delete(did, bool(delete_file))

    def play(self, did):
        os.startfile(downloads.DL_DIR / downloads.DL[did]["file"])

    def open_folder(self):
        downloads.DL_DIR.mkdir(exist_ok=True)
        os.startfile(downloads.DL_DIR)


def fill(window, page):
    """Right-click menu of WebView2 (pywebview turns it off), only with the text commands: "Reload" would empty the page."""
    from System import Action

    def requested(sender, args):
        items = args.MenuItems
        for i in reversed(range(items.Count)):
            if items[i].Name not in MENU:
                items.RemoveAt(i)
        args.Handled = items.Count == 0

    def on():
        core = window.native.browser.webview.CoreWebView2
        core.ContextMenuRequested += requested
        core.Settings.AreDefaultContextMenusEnabled = True
    window.events.loaded.wait()
    window.native.Invoke(Action(on))
    window.load_html(page)  # WebView2 applies the setting from the next page load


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
    win = webview.create_window(NAME, html="<body style='background:#09090d'>", js_api=Api(), width=1040, height=760,
                                min_size=(560, 480), background_color="#09090d", text_select=True)
    webview.start(fill, (win, page.read_text(encoding="utf-8")))
