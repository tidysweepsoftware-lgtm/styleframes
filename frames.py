"""The Screenshots page: scans videos and saves one clear picture of every different scene, for training an AI art style.

How a video is scanned:
1. FFmpeg reads small grey copies of the frames (keyframes in Fast mode, one per second in Thorough mode).
2. Frames that look alike in a row are one scene. From each scene the sharpest frame is taken, so crossfades and
   motion blur are skipped.
3. Dark, empty or blurry frames are dropped, and so are scenes that look like a picture already kept (the same
   picture shown again, or zoomed a little).
4. The kept moments are saved at full size, with black bars and (if set) the subtitle strip cut off.

This is the engine of version 1.1.0, unchanged; only the window around it is new (1.2.0).
"""
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import numpy as np
from PIL import Image

try:
    import yt_dlp  # bundled in the Desktop build
except Exception:  # pragma: no cover
    yt_dlp = None

VIDEO_TYPES = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".wmv", ".flv", ".ts")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
TW, TH = 256, 144  # the small grey copy used to compare frames


class Stopped(Exception):
    pass


def download_videos(urls, folder, ffmpeg, job, on_progress, on_done):
    """Download each link (one video each, best quality up to 1080p, as MP4) into folder; on_done(path) per video."""
    os.makedirs(folder, exist_ok=True)

    def hook(d):
        if job.stop:
            raise Stopped()
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            on_progress(100 * d.get("downloaded_bytes", 0) / total if total else 0, d.get("info_dict", {}).get("title", ""))

    opts = {
        "outtmpl": os.path.join(folder, "%(title).80s [%(id)s].%(ext)s"),
        "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4", "noplaylist": True, "windowsfilenames": True, "quiet": True, "no_warnings": True,
        "progress_hooks": [hook], "noprogress": True,
    }
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg
    if find_node():
        opts["js_runtimes"] = {"node": {"path": find_node()}}
    results = []
    with yt_dlp.YoutubeDL(opts) as ydl:
        for url in urls:
            if job.stop:
                break
            try:
                info = ydl.extract_info(url, download=True)
                path = (info.get("requested_downloads") or [{}])[0].get("filepath") or ydl.prepare_filename(info)
                if path and os.path.isfile(path):
                    on_done(path)
                    results.append((url, path, None))
                else:
                    results.append((url, None, "the file was not saved"))
            except Stopped:
                break
            except Exception as e:  # one bad link does not stop the others
                results.append((url, None, re.sub(r"\x1b\[[0-9;]*m", "", str(e)).replace("ERROR: ", "")[:160]))
    return results


CHANGE = {"Low": 10.0, "Normal": 16.0, "High": 26.0}  # how different a frame must be to start a new scene
SAME_PICTURE = {"Low": 6, "Normal": 9, "High": 12}  # hash bits: below this, two scenes are the same picture
SIZES = {"Original": None, "1024": 1024, "1280": 1280, "1536": 1536, "2048": 2048}


def find_ffmpeg():
    here = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    for p in (os.path.join(here, "ffmpeg.exe"), shutil.which("ffmpeg"),
              os.path.join(os.path.expanduser("~"), "StoryForge", "tools", "ffmpeg", "ffmpeg.exe")):
        if p and os.path.isfile(p):
            return p
    return None


def find_node():
    """Node, when it is installed: YouTube links are read more reliably with it."""
    return shutil.which("node")


def clock(t):
    t = int(t)
    return f"{t // 3600:02d}-{t % 3600 // 60:02d}-{t % 60:02d}"


def safe_name(name, most=60):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name[:most].strip(" .") or "video"


# ---------- Scanning ----------

def video_info(ffmpeg, path):
    """Duration in seconds and the black-bar crop (w:h:x:y) or None."""
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", path], capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    return dur


def detect_bars(ffmpeg, path, dur):
    """Look at a few moments of the video for black bars; the crop that fits all of them."""
    crops = []
    for frac in (0.2, 0.4, 0.6, 0.8):
        r = subprocess.run([ffmpeg, "-hide_banner", "-ss", f"{dur * frac:.1f}", "-i", path, "-t", "3", "-vf", "cropdetect=24:2:0",
                            "-an", "-f", "null", "-"], capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
        found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", r.stderr)
        if found:
            crops.append(tuple(map(int, found[-1])))
    if not crops:
        return None
    # The largest picture area seen (a dark scene must not crop away real picture).
    w = max(c[0] for c in crops); h = max(c[1] for c in crops)
    x = min(c[2] for c in crops); y = min(c[3] for c in crops)
    return (w, h, x, y)


def read_frames(ffmpeg, path, mode, start, end, job):
    """Yield (time, grey frame TWxTH) from the video."""
    args = [ffmpeg, "-hide_banner", "-nostats"]
    if mode == "Fast":
        args += ["-skip_frame", "nokey"]
    args += ["-ss", f"{start:.2f}", "-i", path, "-t", f"{max(1.0, end - start):.2f}", "-an", "-sn"]
    vf = f"scale={TW}:{TH}:flags=area,format=gray,showinfo"
    if mode != "Fast":
        vf = "fps=1," + vf
    args += ["-vf", vf, "-fps_mode", "vfr", "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    job.proc = p
    times = []

    def stderr_reader():
        for line in iter(p.stderr.readline, b""):
            m = re.search(rb"pts_time:\s*([\d.]+)", line)
            if m:
                times.append(float(m.group(1)))

    th = threading.Thread(target=stderr_reader, daemon=True)
    th.start()
    size = TW * TH
    k = 0
    while True:
        if job.stop:
            p.kill()
            break
        buf = p.stdout.read(size)
        if len(buf) < size:
            break
        # The time of this frame comes from showinfo on stderr; wait a moment for it.
        for _ in range(200):
            if len(times) > k:
                break
            time.sleep(0.005)
        t = start + (times[k] if len(times) > k else k)
        k += 1
        yield t, np.frombuffer(buf, dtype=np.uint8).reshape(TH, TW)
    p.wait()
    job.proc = None


def sharpness(g):
    g = g.astype(np.float32)
    lap = -4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    return float(lap.var())


def small(g):
    """32x18 average: tolerant of slow zooms and pans, so a moving picture stays one scene."""
    return g.reshape(18, 8, 32, 8).mean(axis=(1, 3))


def dhash(g):
    s = np.asarray(Image.fromarray(g).resize((17, 16), Image.BILINEAR), dtype=np.int16)
    return (s[:, 1:] > s[:, :-1]).flatten()


def pick_moments(frames, s, job):
    """Group frames into scenes and choose the sharpest usable frame of each new-looking scene."""
    change = CHANGE[s["change"]]
    same = SAME_PICTURE[s["change"]]
    scenes, cur = [], None
    for t, g in frames:
        sm = small(g)
        if cur is None or float(np.abs(sm - cur["ref"]).mean()) > change:
            if cur:
                scenes.append(cur)
            cur = {"ref": sm, "best": None, "start": t}
        mean, std = float(g.mean()), float(g.std())
        usable = 18 < mean < 240 and std > 14  # not black, not white, not an empty screen
        sh = sharpness(g)
        if usable and (cur["best"] is None or sh > cur["best"][1]):
            cur["best"] = (t, sh, g)
        cur["end"] = t
        job.scanned_to = t
    if cur:
        scenes.append(cur)
    # Blur: compared with the video's own sharp scenes, so soft art styles are not all thrown out.
    sharp_values = [sc["best"][1] for sc in scenes if sc["best"]]
    if not sharp_values:
        return []
    floor = float(np.percentile(sharp_values, 50)) * 0.25
    kept, hashes = [], []
    for sc in scenes:
        if not sc["best"] or sc["best"][1] < floor:
            continue
        h = dhash(sc["best"][2])
        if any(int(np.count_nonzero(h != o)) < same for o in hashes):
            continue  # the same picture again
        if kept and sc["best"][0] - kept[-1][0] < s["gap"]:
            # Too close to the last one: keep the sharper of the two.
            if sc["best"][1] > kept[-1][1]:
                kept[-1] = (sc["best"][0], sc["best"][1]); hashes[-1] = h
            continue
        kept.append((sc["best"][0], sc["best"][1])); hashes.append(h)
    if len(kept) > s["max"]:
        idx = np.linspace(0, len(kept) - 1, s["max"]).round().astype(int)
        kept = [kept[i] for i in sorted(set(idx.tolist()))]
    return [t for t, _ in kept]


def save_frame(ffmpeg, path, t, crop, s, out_file):
    filters = []
    if crop:
        filters.append("crop={}:{}:{}:{}".format(*crop))
    if s["subs"]:
        filters.append(f"crop=iw:trunc(ih*{1 - s['subs'] / 100:.3f}/2)*2:0:0")
    size = SIZES.get(s["size"])
    if size:
        filters.append(f"scale='if(gte(iw,ih),min({size},iw),-2)':'if(gte(iw,ih),-2,min({size},ih))':flags=lanczos")
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1"]
    if filters:
        args += ["-vf", ",".join(filters)]
    args += (["-q:v", "2"] if s["fmt"] == "JPG" else ["-compression_level", "6"]) + ["-y", out_file]
    subprocess.run(args, capture_output=True, creationflags=NO_WINDOW)
    return os.path.isfile(out_file)


class Job:
    def __init__(self):
        self.stop = False
        self.proc = None
        self.scanned_to = 0.0
