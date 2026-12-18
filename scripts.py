"""The Scripts page: reads what is said in a video and saves it as a text file.

1. A link: the video's own captions are read (written ones first, then YouTube's automatic ones). Nothing is
   downloaded but the captions, so it takes seconds.
2. No captions, or a video file from this PC: the speech is written down by the listener that StoryForge installs
   with its voices (Whisper). It runs on the processor at low priority, so StoryForge keeps the graphics card.

Each script is one .txt file: the title, where it came from, a line of dashes, then the script in paragraphs.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile

from frames import NO_WINDOW, Stopped, find_node, safe_name, video_info, yt_dlp

LINE = "-" * 40
LOW_PRIORITY = 0x00004000 if os.name == "nt" else 0  # BELOW_NORMAL_PRIORITY_CLASS
HOME = os.path.join(os.path.expanduser("~"), "StoryForge")  # StoryForge's engines
LISTENER = os.path.join(HOME, ".venv-voice", "Scripts", "python.exe")
LISTENER_MODELS = os.path.join(HOME, "models", "voices", "hf")


def can_listen():
    return os.path.isfile(LISTENER) and os.path.isdir(os.path.join(LISTENER_MODELS, "hub", "models--openai--whisper-base.en"))


# ---------- Captions ----------

def pick_track(info):
    """The best caption track as (formats, is it English), or None. People-written ones come before automatic ones,
    and English before the video's own language: StoryForge works in English."""
    subs = {k: v for k, v in (info.get("subtitles") or {}).items() if k != "live_chat"}
    auto = info.get("automatic_captions") or {}
    own = (info.get("language") or "").split("-")[0]
    english = [k for k in subs if k == "en" or k.startswith("en-")]
    if english:
        return subs[sorted(english, key=len)[0]], True
    for k in ("en-orig", "en"):
        if k in auto:
            return auto[k], True
    for tracks in (subs, auto):
        for k in [own, f"{own}-orig"] + sorted(tracks, key=lambda k: not k.endswith("-orig")):
            if k and k in tracks:
                return tracks[k], False
    return None


def words_from_json3(data):
    """YouTube's own format: every word with its time, so a rolling caption is never read twice."""
    out = []
    for ev in json.loads(data).get("events", []):
        for seg in ev.get("segs") or []:
            for w in seg.get("utf8", "").split():
                out.append(((ev.get("tStartMs", 0) + seg.get("tOffsetMs", 0)) / 1000, w))
    return out


def words_from_vtt(text):
    """WebVTT captions (other sites). A line that rolls over into the next caption is dropped."""
    out, at, last = [], 0.0, ["", ""]
    for raw in text.replace("\r", "").split("\n"):
        m = re.match(r"(?:(\d+):)?(\d+):(\d+)[.,](\d+)\s+-->", raw.strip())
        if m:
            at = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000
            continue
        line = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", raw)).strip()
        if not line or line.isdigit() or line in last or re.match(r"WEBVTT|Kind:|Language:|NOTE\b|STYLE\b", line):
            continue
        last = [last[1], line]
        out += [(at, w) for w in line.split()]
    return out


ENTITIES = {"&nbsp;": " ", "&amp;": "&", "&#39;": "'", "&quot;": '"', "&lt;": "<", "&gt;": ">"}


def to_script(words):
    """Timed words -> paragraphs. A paragraph ends at the end of a sentence, sooner when the speaker pauses there.
    Captions without any full stops are cut at the pauses alone."""
    marked = []
    for t, w in words:
        for a, b in ENTITIES.items():
            w = w.replace(a, b)
        if w.strip(">\u266a\u200b- "):
            marked.append((t, w.lstrip(">\u266a\u200b")))
    # [Music], [Applause] and the like, also when the note is more than one word.
    clean, skip = [], 0
    for t, w in marked:
        if skip:
            skip = 0 if "]" in w else skip - 1
        elif w.startswith("["):
            skip = 0 if "]" in w else 6
        else:
            clean.append((t, w))
    stops = sum(1 for _, w in clean if re.search(r"[.!?][\"'\u201d\u2019)]*$", w))
    punctuated = stops * 60 > len(clean)
    paras, cur = [], []
    for k, (t, w) in enumerate(clean):
        cur.append(w)
        gap = clean[k + 1][0] - t if k + 1 < len(clean) else 0
        ends = bool(re.search(r"[.!?][\"'\u201d\u2019)]*$", w)) if punctuated else gap > 1.0
        if (ends and (len(cur) >= 80 or (len(cur) >= 35 and gap > 1.3))) or len(cur) >= 220:
            paras.append(" ".join(cur))
            cur = []
    if cur:
        if paras and len(cur) < 15:
            paras[-1] += " " + " ".join(cur)
        else:
            paras.append(" ".join(cur))
    return "\n\n".join(paras)


# ---------- Listening (no captions) ----------

# Runs in StoryForge's voice environment. The sound is cut at its quietest moment every half minute, so no word is
# cut in two, and each piece is reported as soon as it is written down.
LISTEN_CODE = r'''
import json, sys
import numpy as np, soundfile as sf, torch
from transformers import pipeline
torch.set_num_threads(4)
audio, rate = sf.read(sys.argv[1], dtype="float32")
asr = pipeline("automatic-speech-recognition", model="openai/whisper-base.en", device=-1)
step, at = rate // 10, 0
while at < len(audio):
    end = min(len(audio), at + 29 * rate)
    if end < len(audio):
        tail = audio[end - 8 * rate:end]
        loud = [float(np.abs(tail[k:k + step]).mean()) for k in range(0, len(tail) - step, step)]
        end = end - 8 * rate + int(np.argmin(loud)) * step + step // 2
    piece = audio[at:end]
    text = ""
    if len(piece) > rate // 2 and float(np.abs(piece).max()) > 0.005:
        text = str(asr({"raw": np.ascontiguousarray(piece), "sampling_rate": rate})["text"]).strip()
    print(json.dumps({"at": at / rate, "to": end / rate, "of": len(audio) / rate, "text": text}), flush=True)
    at = end
'''


def listen(ffmpeg, media, job, on_progress):
    """Write down the speech of a video or sound file."""
    folder = tempfile.mkdtemp(prefix="styleframes-")
    try:
        wav, code = os.path.join(folder, "sound.wav"), os.path.join(folder, "listen.py")
        r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", media, "-vn", "-ac", "1", "-ar", "16000", wav],
                           capture_output=True, creationflags=NO_WINDOW | LOW_PRIORITY)
        if r.returncode or not os.path.isfile(wav):
            raise RuntimeError("this file has no sound that can be read")
        with open(code, "w", encoding="utf-8") as f:
            f.write(LISTEN_CODE)
        env = {**os.environ, "HF_HOME": LISTENER_MODELS, "HF_HUB_OFFLINE": "1", "CUDA_VISIBLE_DEVICES": "-1",
               "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        with open(os.path.join(folder, "errors.txt"), "w+", encoding="utf-8", errors="replace") as err:
            p = subprocess.Popen([LISTENER, code, wav], stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8",
                                 env=env, creationflags=NO_WINDOW | LOW_PRIORITY)
            job.proc = p
            words = []
            for line in p.stdout:
                if not line.startswith("{"):
                    continue
                d = json.loads(line)
                words += [(d["at"], w) for w in d["text"].split()]
                on_progress(100 * d["to"] / max(1, d["of"]))
            p.wait()
            job.proc = None
            if job.stop:
                raise Stopped()
            if p.returncode:
                err.seek(0)
                raise RuntimeError("the speech could not be read: " + (err.read().strip().split("\n")[-1][:140] or "unknown error"))
        return words
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# ---------- One script ----------

def plain_error(e):
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).replace("ERROR: ", "")
    text = re.sub(r"^\[[^\]]+\]\s*(?:[\w-]{6,}:\s*)?", "", text).strip()
    if re.search(r"429|Too Many Requests", text):
        return "The site is limiting this PC right now. Try again in an hour."
    if re.search(r"getaddrinfo|timed out|Failed to resolve|urlopen error", text):
        return "No connection to the site. Check the internet and try again."
    if re.search(r"Unsupported URL", text):
        return "This link is not a video that can be read."
    return (text.split("\n")[0][:170] or "unknown error")


def script_from_link(url, ffmpeg, job, note):
    """-> dict with title, text and where it came from."""
    note("Looking at the video", None)
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True, "noprogress": True, "logger": Quiet()}
    if find_node():
        opts["js_runtimes"] = {"node": {"path": find_node()}}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        if info.get("entries") is not None:
            raise RuntimeError("This is a list of videos. Paste the link of one video.")
        if job.stop:
            raise Stopped()
        meta = {"title": info.get("title") or "video", "channel": info.get("channel") or info.get("uploader") or "",
                "link": info.get("webpage_url") or url, "length": int(info.get("duration") or 0), "views": info.get("view_count"),
                "date": info.get("upload_date") or ""}
        track = pick_track(info)
        words = []
        if track:
            note("Reading the captions", None)
            formats = {f.get("ext"): f for f in track[0]}
            f = formats.get("json3") or formats.get("vtt")
            if f:
                data = ydl.urlopen(f["url"]).read().decode("utf-8", "replace")
                words = words_from_json3(data) if f["ext"] == "json3" else words_from_vtt(data)
    if len(words) >= 20:
        return {**meta, "text": to_script(words), "from": "captions" if track[1] else "captions, not in English"}
    if not can_listen():
        raise RuntimeError("This video has no captions. To read videos without captions, install the narrator voices in StoryForge's Setup.")
    if not ffmpeg:
        raise RuntimeError("This video has no captions, and FFmpeg is needed to listen to it.")
    folder = tempfile.mkdtemp(prefix="styleframes-")
    try:
        def hook(d):
            if job.stop:
                raise Stopped()
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            note("No captions: getting the sound", 30 * d.get("downloaded_bytes", 0) / total if total else None)
        with yt_dlp.YoutubeDL({**opts, "skip_download": False, "format": "ba[ext=m4a]/ba/b", "progress_hooks": [hook],
                               "outtmpl": os.path.join(folder, "sound.%(ext)s")}) as ydl:
            ydl.extract_info(url, download=True)
        files = [f for f in os.listdir(folder) if not f.endswith(".part")]
        if not files:
            raise RuntimeError("The sound of this video could not be downloaded.")
        words = listen(ffmpeg, os.path.join(folder, files[0]), job, lambda p: note("Writing down the speech", 30 + 0.7 * p))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return {**meta, "text": to_script(words), "from": "speech"}


def script_from_file(path, ffmpeg, job, note):
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found, so the sound of the video cannot be read.")
    if not can_listen():
        raise RuntimeError("To read the speech of a video file, install the narrator voices in StoryForge's Setup.")
    note("Writing down the speech", None)
    words = listen(ffmpeg, path, job, lambda p: note("Writing down the speech", p))
    return {"title": os.path.splitext(os.path.basename(path))[0], "channel": "", "link": path, "length": int(video_info(ffmpeg, path)),
            "views": None, "date": "", "text": to_script(words), "from": "speech"}


class Quiet:
    """yt-dlp would print its messages to a console that is not there."""
    def debug(self, _): pass
    info = warning = error = debug


# ---------- The files ----------

def hms(sec):
    sec = int(sec or 0)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def save_script(folder, s):
    """Write the script; the same video again replaces its own file, another video with the same title gets a number."""
    os.makedirs(folder, exist_ok=True)
    base, k = safe_name(s["title"], 90), 1
    while True:
        path = os.path.join(folder, f"{base}{'' if k == 1 else f' ({k})'}.txt")
        old = read_script(path) if os.path.exists(path) else None
        if not os.path.exists(path) or (old and old["link"] == s["link"]):
            break
        k += 1
    n = len(s["text"].split())
    head = [s["title"]]
    if s["channel"]:
        head.append(f"Channel: {s['channel']}")
    head.append(f"Link: {s['link']}")
    if s["date"]:
        head.append(f"Published: {s['date'][:4]}-{s['date'][4:6]}-{s['date'][6:8]}")
    if s["views"] is not None:
        head.append(f"Views: {s['views']:,}")
    head += [f"Length: {hms(s['length'])}", f"Words: {n:,}", f"Read from: {s['from']}", LINE]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(head) + "\n\n" + s["text"] + "\n")
    return path


def read_script(path, text=False):
    """A script file -> its facts (and the script when asked), or None when it is some other text file."""
    try:
        with open(path, encoding="utf-8") as f:
            head = []
            for line in f:
                line = line.rstrip("\n")
                if line == LINE:
                    break
                head.append(line)
                if len(head) > 12:
                    return None
            else:
                return None
            facts = dict(h.split(": ", 1) for h in head[1:] if ": " in h)
            if not head or "Link" not in facts:
                return None
            out = {"path": path, "title": head[0], "link": facts["Link"], "channel": facts.get("Channel", ""), "views": facts.get("Views", ""),
                   "length": facts.get("Length", ""), "words": facts.get("Words", ""), "date": facts.get("Published", ""),
                   "from": facts.get("Read from", ""), "at": os.path.getmtime(path)}
            body = f.read() if text else f.read(1200)
            if text:
                out["text"] = body.strip()
            else:  # the first lines, for the list
                start = " ".join(body.split())
                out["start"] = start if len(start) <= 260 else start[:260].rsplit(" ", 1)[0] + "\u2026"
            return out
    except (OSError, UnicodeDecodeError, ValueError):
        return None


def list_scripts(folder, most=300):
    try:
        files = [e.path for e in os.scandir(folder) if e.is_file() and e.name.lower().endswith(".txt")]
    except OSError:
        return []
    out = [s for s in map(read_script, files) if s]
    return sorted(out, key=lambda s: -s["at"])[:most]
