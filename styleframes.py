"""StyleFrames by TidySweep Software. A companion for StoryForge with two pages:

  Scripts      reads what is said in a video and saves it as text, for story ideas (scripts.py)
  Screenshots  saves one clear picture of every different scene, for training a drawing style (frames.py)

This file is the window: the pages are in ui/ (the same look as StoryForge) and call the methods of Api.
"""
import base64
import ctypes
import io
import json
import os
import re
import sys
import threading

import webview
from PIL import Image

import frames
import scripts
from frames import CHANGE, SIZES, VIDEO_TYPES, Job, Stopped, clock, safe_name

APP = "StyleFrames"
VERSION = "1.2.0"
COMPANY = "TidySweep Software"
EMAIL = "tidysweepsoftware@gmail.com"
HOMEPAGE = "https://tidysweepsoftware.com/apps/styleframes.html"
SOURCE = "https://github.com/tidysweepsoftware-lgtm/styleframes"
USER = os.path.expanduser("~")
BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))

SETTINGS_FILE = os.path.join(os.environ.get("APPDATA", USER), APP, "settings.json")
DEFAULTS = {
    "page": "scripts",
    "scripts_out": os.path.join(USER, "Documents", "StyleFrames scripts"),
    "out": os.path.join(USER, "Pictures", "StyleFrames"),
    "dl_out": os.path.join(USER, "Videos", "StyleFrames downloads"),
    "max": 150, "gap": 4, "change": "Normal", "skip_start": 15, "skip_end": 30,
    "bars": True, "subs": 0, "size": "Original", "fmt": "JPG", "per_video": True, "mode": "Fast",
}
NUMBERS = {"max": (1, 5000), "gap": (0, 600), "skip_start": (0, 3600), "skip_end": (0, 3600), "subs": (0, 45)}
CHOICES = {"page": ("scripts", "frames"), "change": tuple(CHANGE), "size": tuple(SIZES), "fmt": ("JPG", "PNG"), "mode": ("Fast", "Thorough")}
FOLDERS = {"scripts_out": "Where should the scripts be saved?", "out": "Where should the pictures be saved?",
           "dl_out": "Where should downloaded videos be saved?"}
# Links are only read in the Desktop version: the Microsoft Store does not accept apps that download from video
# sites. A Store install runs from the WindowsApps folder, so it hides the links by itself.
STORE_INSTALL = "\\windowsapps\\" in os.path.abspath(sys.executable).lower()
CAN_DOWNLOAD = frames.yt_dlp is not None and not STORE_INSTALL


def checked(s):
    """Settings with every value in its allowed range (a wrong one becomes the default)."""
    out = dict(DEFAULTS)
    for k, d in DEFAULTS.items():
        v = s.get(k, d)
        if k in NUMBERS:
            try:
                v = max(NUMBERS[k][0], min(NUMBERS[k][1], int(v)))
            except (TypeError, ValueError):
                v = d
        elif k in CHOICES:
            v = v if v in CHOICES[k] else d
        elif isinstance(d, bool):
            v = bool(v)
        elif not (isinstance(v, str) and v.strip()):
            v = d
        out[k] = v
    return out


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            return checked(json.load(f))
    except Exception:
        return dict(DEFAULTS)


def links_in(text):
    return list(dict.fromkeys(re.findall(r"https?://[^\s<>\"']+", str(text or ""))))


class Api:
    """What the pages can ask for. Names starting with _ are not reachable from the pages."""

    def __init__(self):
        self._window = None
        self._lock = threading.RLock()
        self._s = load_settings()
        self._ffmpeg = frames.find_ffmpeg()
        self._queue = []     # scripts: {id, link, title, state: waiting|working|failed, note}
        self._videos = []    # screenshots: {path, name, length, status, state}
        self._pics = []      # the pictures of this run: {path, name, img}
        self._run_no = 0
        self._next = 1
        self._changed = 0    # goes up when a script was saved, so the page reads the folder again
        self._jobs = {"scripts": None, "frames": None}   # {job, title, sub, pct}
        self._said = {"scripts": None, "frames": None}   # the last result, in words: {text, bad}

    # ---------- state ----------
    def state(self):
        with self._lock:
            return {
                "s": dict(self._s), "version": VERSION, "ffmpeg": bool(self._ffmpeg), "canDownload": CAN_DOWNLOAD,
                "canListen": scripts.can_listen(), "queue": [dict(q) for q in self._queue], "videos": [dict(v) for v in self._videos],
                "pics": len(self._pics), "run": self._run_no, "changed": self._changed, "said": dict(self._said),
                "jobs": {k: ({"title": j["title"], "sub": j["sub"], "pct": self._percent(j), "stopping": j["job"].stop} if j else None)
                         for k, j in self._jobs.items()},
            }

    @staticmethod
    def _percent(j):
        job = j["job"]
        if getattr(job, "phase", "") == "scan":  # the scan is the first 70 % of one video
            return j["base"] + j["share"] * 0.7 * min(1, (job.scanned_to - job.start) / max(1.0, job.end - job.start))
        return j["pct"]

    def _save(self):
        try:
            os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self._s, f, indent=1)
        except OSError:
            pass

    def set(self, changes):
        with self._lock:
            self._s = checked({**self._s, **{k: v for k, v in dict(changes).items() if k in DEFAULTS}})
            self._save()
        return self.state()

    def _begin(self, kind, title):
        with self._lock:
            if self._jobs[kind]:
                return None
            job = Job()
            self._jobs[kind] = {"job": job, "title": title, "sub": "", "pct": None, "base": 0, "share": 100}
            self._said[kind] = None
            return job

    def _say(self, kind, title=None, sub=None, pct=None):
        with self._lock:
            j = self._jobs[kind]
            if j:
                j["title"], j["sub"], j["pct"] = title or j["title"], j["sub"] if sub is None else sub, pct

    def _end(self, kind, text, bad=False):
        with self._lock:
            self._jobs[kind] = None
            self._said[kind] = {"text": text, "bad": bad}

    def stop(self, kind):
        with self._lock:
            j = self._jobs.get(kind)
        if j:
            j["job"].stop = True
            try:
                if j["job"].proc:
                    j["job"].proc.kill()
            except OSError:
                pass
        return self.state()

    # ---------- folders ----------
    def select_folder(self, key):
        if key not in FOLDERS:
            return self.state()
        start = self._s[key]  # the picker opens in the chosen folder, or the nearest one above it that exists
        while not os.path.isdir(start) and os.path.dirname(start) != start:
            start = os.path.dirname(start)
        got = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=start if os.path.isdir(start) else USER)
        if got:
            return self.set({key: os.path.normpath(got[0] if isinstance(got, (list, tuple)) else got)})
        return self.state()

    def open_folder(self, key):
        folder = self._s.get(key) if key in FOLDERS else None
        if folder:
            try:
                os.makedirs(folder, exist_ok=True)
                os.startfile(folder)
            except OSError as e:
                return {"error": f"Cannot open that folder: {e.strerror or e}"}
        return {}

    def open_web(self, which="home"):
        os.startfile(SOURCE if which == "source" else HOMEPAGE)

    # ---------- scripts ----------
    def scripts(self):
        return scripts.list_scripts(self._s["scripts_out"])

    def script(self, path):
        return scripts.read_script(path, text=True) if self._is_script(path) else None

    def open_script(self, path):
        if self._is_script(path) and os.path.isfile(path):
            os.startfile(path)

    def _is_script(self, path):
        return str(path).lower().endswith(".txt") and os.path.normcase(os.path.dirname(os.path.abspath(path))) == os.path.normcase(os.path.abspath(self._s["scripts_out"]))

    def get_scripts(self, text):
        links = links_in(text) if CAN_DOWNLOAD else []
        if not links:
            return {"error": "Paste one or more video links first. They start with https://"}
        return self._enqueue([(u, u, False) for u in links])

    def scripts_from_files(self):
        got = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=self._types())
        return self._enqueue([(os.path.normpath(p), os.path.basename(p), True) for p in got]) if got else self.state()

    def forget(self, ident):
        with self._lock:
            self._queue = [q for q in self._queue if q["id"] != ident or q["state"] == "working"]
        return self.state()

    def _enqueue(self, items):
        with self._lock:
            for link, title, is_file in items:
                self._queue = [q for q in self._queue if not (q["link"] == link and q["state"] == "failed")]
                if not any(q["link"] == link for q in self._queue):
                    self._queue.append({"id": self._next, "link": link, "title": title, "file": is_file, "state": "waiting", "note": "Waiting"})
                    self._next += 1
            job = self._begin("scripts", "Getting the scripts")
        if job:
            threading.Thread(target=self._read_scripts, args=(job,), daemon=True).start()
        return self.state()

    def _read_scripts(self, job):
        saved = failed = 0
        while True:
            with self._lock:
                q = next((q for q in self._queue if q["state"] == "waiting"), None)
                if job.stop or not q:
                    # Ending and looking for the next link happen under one lock: a link added now starts a new run.
                    self._queue = [x for x in self._queue if x["state"] == "failed"]
                    parts = [f"{saved} script{'s' if saved != 1 else ''} saved"] + ([f"{failed} could not be read"] if failed else [])
                    self._end("scripts", ("Stopped: " if job.stop else "") + ", ".join(parts), bad=bool(failed and not saved))
                    return
                q["state"], q["note"] = "working", "Starting"
                left = sum(1 for x in self._queue if x["state"] == "waiting")

            def note(text, pct):
                with self._lock:
                    q["note"] = text + (f", {pct:.0f}%" if pct is not None else "")
                self._say("scripts", sub=text + (f" · {left} more waiting" if left else ""), pct=pct)

            try:
                s = (scripts.script_from_file if q["file"] else scripts.script_from_link)(q["link"], self._ffmpeg, job, note)
                if len(s["text"].split()) < 5:
                    raise RuntimeError("Nothing is said in this video.")
                with self._lock:
                    folder = self._s["scripts_out"]
                scripts.save_script(folder, s)
                saved += 1
                with self._lock:
                    self._queue.remove(q)
                    self._changed += 1
            except Exception as e:
                if job.stop or isinstance(e, Stopped):
                    q["state"] = "waiting"
                    continue
                failed += 1
                with self._lock:
                    q["state"], q["note"] = "failed", scripts.plain_error(e)

    # ---------- videos ----------
    @staticmethod
    def _types():
        return ("Videos (" + ";".join(f"*{e}" for e in VIDEO_TYPES) + ")", "All files (*.*)")

    def add_videos(self):
        got = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=self._types())
        self._add(got or [])
        return self.state()

    def add_video_folder(self):
        got = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if got:
            folder = got[0] if isinstance(got, (list, tuple)) else got
            try:
                self._add(sorted(os.path.join(folder, f) for f in os.listdir(folder)))
            except OSError as e:
                return {"error": f"Cannot read that folder: {e.strerror or e}"}
        return self.state()

    def _add(self, paths):
        for p in paths:
            p = os.path.normpath(p)
            if not p.lower().endswith(VIDEO_TYPES) or any(v["path"] == p for v in self._videos):
                continue
            length = frames.video_info(self._ffmpeg, p) if self._ffmpeg else 0
            with self._lock:
                self._videos.append({"path": p, "name": os.path.basename(p), "length": scripts.hms(length) if length else "", "status": "Ready", "state": "ready"})

    def remove_video(self, path):
        with self._lock:
            if not self._jobs["frames"]:
                self._videos = [v for v in self._videos if v["path"] != path]
        return self.state()

    def clear_videos(self):
        with self._lock:
            if not self._jobs["frames"]:
                self._videos = []
        return self.state()

    def download(self, text):
        links = links_in(text) if CAN_DOWNLOAD else []
        if not links:
            return {"error": "Paste one or more video links first. They start with https://"}
        if not self._ffmpeg:
            return {"error": "FFmpeg was not found, so videos cannot be downloaded."}
        job = self._begin("frames", "Downloading the video" + ("s" if len(links) > 1 else ""))
        if not job:
            return {"error": "Wait until the running job is finished."}
        threading.Thread(target=self._download, args=(links, self._s["dl_out"], job), daemon=True).start()
        return self.state()

    def _download(self, links, folder, job):
        done = []
        try:
            def saved(path):
                done.append(path)
                self._add([path])
            results = frames.download_videos(links, folder, self._ffmpeg, job,
                                             lambda pct, title: self._say("frames", sub=title, pct=pct), saved)
            bad = [(u, scripts.plain_error(e)) for u, p, e in results if not p]
        except Exception as e:
            bad = [(folder, scripts.plain_error(e))]
        n = len(done)
        text = ("Stopped: " if job.stop else "") + f"{n} video{'s' if n != 1 else ''} downloaded"
        if bad and not job.stop:
            text += f", {len(bad)} failed: {bad[0][1]}"
        self._end("frames", text, bad=bool(bad) and not job.stop)

    # ---------- screenshots ----------
    def pics(self, run, start):
        with self._lock:
            return {"run": self._run_no, "pics": self._pics[int(start):int(start) + 60] if run == self._run_no else []}

    def open_pic(self, path):
        if any(p["path"] == path for p in self._pics) and os.path.isfile(path):
            os.startfile(path)

    def start(self):
        if not self._ffmpeg:
            return {"error": "FFmpeg was not found. Put ffmpeg.exe next to StyleFrames.exe, then start StyleFrames again."}
        if not self._videos:
            return {"error": "Add a video first."}
        s = dict(self._s)
        try:
            os.makedirs(s["out"], exist_ok=True)
        except OSError as e:
            return {"error": f"Cannot use the folder for the pictures: {e.strerror or e}"}
        job = self._begin("frames", "Making the screenshots")
        if not job:
            return {"error": "Wait until the running job is finished."}
        with self._lock:
            self._pics, self._run_no = [], self._run_no + 1
            videos = list(self._videos)
            for v in videos:
                v["status"], v["state"] = "Waiting", "ready"
        threading.Thread(target=self._shoot, args=(videos, s, job), daemon=True).start()
        return self.state()

    def _mark(self, v, status, state):
        with self._lock:
            v["status"], v["state"] = status, state

    def _shoot(self, videos, s, job):
        total = failed = 0
        for k, v in enumerate(videos):
            if job.stop:
                self._mark(v, "Ready", "ready")
                continue
            path, base, share = v["path"], 100 * k / len(videos), 100 / len(videos)
            which = f"Video {k + 1} of {len(videos)}: " if len(videos) > 1 else ""
            job.phase = ""
            with self._lock:
                self._jobs["frames"].update(base=base, share=share)
            self._mark(v, "Scanning", "working")
            self._say("frames", sub=f"{which}looking through {v['name']}", pct=base)
            try:
                dur = frames.video_info(self._ffmpeg, path)
                if dur <= 0:
                    raise RuntimeError("cannot read this video")
                start = min(s["skip_start"], dur * 0.3)
                end = max(start + 1, dur - min(s["skip_end"], dur * 0.3))
                crop = frames.detect_bars(self._ffmpeg, path, dur) if s["bars"] else None
                job.start, job.end, job.scanned_to, job.phase = start, end, start, "scan"
                moments = frames.pick_moments(frames.read_frames(self._ffmpeg, path, s["mode"], start, end, job), s, job)
                job.phase = "save"
                title = safe_name(os.path.splitext(v["name"])[0])
                folder = os.path.join(s["out"], title) if s["per_video"] else s["out"]
                os.makedirs(folder, exist_ok=True)
                saved = 0
                for i, t in enumerate(moments):
                    if job.stop:
                        break
                    out_file = os.path.join(folder, f"{title[:30].strip()}_{clock(t)}.{s['fmt'].lower()}")
                    if frames.save_frame(self._ffmpeg, path, t, crop, s, out_file):
                        saved += 1
                        self._show(out_file, t)
                    self._say("frames", sub=f"{which}saving picture {i + 1} of {len(moments)}", pct=base + share * (0.7 + 0.3 * (i + 1) / len(moments)))
                    self._mark(v, f"{saved} saved", "working")
                total += saved
                self._mark(v, f"{saved} saved" + (", stopped" if job.stop else ""), "done" if saved else "ready")
            except Exception as e:
                failed += 1
                self._mark(v, f"Failed: {e}"[:80], "failed")
        job.phase = ""
        self._end("frames", ("Stopped: " if job.stop else "") + f"{total} picture{'s' if total != 1 else ''} saved"
                  + (f", {failed} video{'s' if failed != 1 else ''} failed" if failed else ""), bad=bool(failed and not total))

    def _show(self, path, t):
        """A small copy of a saved picture for the page."""
        try:
            with Image.open(path) as im:
                im.thumbnail((360, 360))
                buf = io.BytesIO()
                im.convert("RGB").save(buf, "JPEG", quality=78)
            img = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
            with self._lock:
                self._pics.append({"path": path, "at": scripts.hms(t), "img": img})
        except Exception:
            pass

    def _closing(self):
        busy = [k for k, j in self._jobs.items() if j]
        if busy:
            what = "Pictures or videos are still being saved." if "frames" in busy else "Scripts are still being read."
            yes = ctypes.windll.user32.MessageBoxW(None, f"{what}\n\nStop and close?", APP, 0x4 | 0x30 | 0x40000) == 6
            if not yes:
                return False
            for k in busy:
                self.stop(k)
        return True


def dark_title_bar(window):
    """The window's own title bar in the colour of the page."""
    try:
        hwnd = int(window.native.Handle.ToInt64())
        for attr, value in ((20, 1), (35, 0x00261D1A), (36, 0x00FBF5F4)):  # dark mode, bar colour, text colour (BGR)
            v = ctypes.c_int(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass


def main():
    api = Api()
    window = webview.create_window(APP, os.path.join(BASE, "ui", "index.html"), js_api=api, width=1360, height=900,
                                   min_size=(1040, 680), background_color="#0c0d12", text_select=True)
    api._window = window
    window.events.closing += api._closing
    window.events.shown += lambda: dark_title_bar(window)
    try:
        webview.start(gui="edgechromium", icon=os.path.join(BASE, "art", "icon.ico"), debug="--debug" in sys.argv)
    except Exception as e:
        ctypes.windll.user32.MessageBoxW(None, f"StyleFrames could not open its window.\n\nIt needs Microsoft Edge WebView2, which is part of Windows 11.\n\n{e}", APP, 0x10)


if __name__ == "__main__":
    main()
