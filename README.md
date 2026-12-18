<div align="center">

<img src="art/icon-1024.png" alt="StyleFrames icon" width="110">

# StyleFrames

**Scripts and screenshots from videos, for your next story and your own art style.**

[**Download for Windows**](https://github.com/tidysweepsoftware-lgtm/styleframes/releases/latest/download/StyleFrames-Setup.exe) &nbsp;·&nbsp;
[**Website**](https://tidysweepsoftware.com/apps/styleframes.html) &nbsp;·&nbsp;
[All versions](https://github.com/tidysweepsoftware-lgtm/styleframes/releases)

Free and open source · No account · No ads · Windows 10 and 11 (64-bit)

<img src="docs/scripts.jpg" alt="The Scripts page: a list of saved scripts on the left, the chosen script on the right" width="100%">

</div>

StyleFrames is a companion for [StoryForge](https://tidysweepsoftware.com/apps/storyforge.html), the app that turns story
ideas into narrated videos. It also works on its own. It has two pages.

## Scripts

Paste the links of one or more videos and get what is said in them as clean text files.

- Reads the video's captions, so a long video takes seconds.
- Shows every script in a list, with its title, channel, length and number of words.
- **Copy for StoryForge** puts the script on the clipboard, ready to paste.
- **Select folder** decides where the text files go.
- Videos without captions, and video files from your PC, are written down from the speech. This uses the narrator voices that
  StoryForge installs, so it needs StoryForge on the same PC.

## Screenshots

Turn videos into a folder of sharp pictures, for example to train a picture style.

<img src="docs/screenshots.jpg" alt="The Screenshots page: videos and the pictures made from them, with the settings on the right" width="100%">

- One full picture of every different scene. Blurry, black, blank and repeated frames are left out.
- Add video files, whole folders, or paste links to download the videos first.
- Choose the size (original, or 1024 to 2048 pixels), JPG or PNG, how many pictures and how far apart.
- Cuts off black bars, and a strip with burned-in subtitles if you want.
- Reads MP4, MKV, WebM, MOV, AVI, M4V, WMV, FLV and TS.

## Install

1. Download [StyleFrames-Setup.exe](https://github.com/tidysweepsoftware-lgtm/styleframes/releases/latest/download/StyleFrames-Setup.exe) and open it.
2. The app is not code-signed yet, so Windows may show "Windows protected your PC". Choose **More info**, then **Run anyway**.
   You can compare the file with `SHA256SUMS.txt` on the release page first.

FFmpeg is included. The window uses Microsoft Edge WebView2, which is part of Windows 11 and most Windows 10 PCs.

## Privacy

No account, no ads and no tracking. Videos, scripts and pictures stay on your PC. StyleFrames goes online only for the links
you paste.

## Use it fairly

Use StyleFrames only with videos you have the right to use, and follow the rules of the website they come from. Scripts and
pictures stay subject to the rights of the video's owner. Take ideas from a script, not its words.

## Build it yourself

You need Windows, Python 3.12 and FFmpeg on the PATH.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python styleframes.py
```

To make the EXE and the setup file, install [Inno Setup 6](https://jrsoftware.org/isinfo.php), put `ffmpeg.exe` and its
licence (as `FFMPEG-LICENSE.txt`) from the [full build](https://www.gyan.dev/ffmpeg/builds/) in a folder named `vendor`, and run:

```powershell
powershell -ExecutionPolicy Bypass -File make-setup.ps1
```

| File | What it does |
| --- | --- |
| `styleframes.py` | The window, and everything the pages can ask for |
| `scripts.py` | Captions, speech and the script text files |
| `frames.py` | Finds the scenes and saves the pictures |
| `ui/` | The two pages |
| `setup/` | The setup file and the third-party notices |
| `tests/` | Opens a test window and drives it |

## Help and licence

Questions, ideas or a problem? Open an [issue](https://github.com/tidysweepsoftware-lgtm/styleframes/issues) or write to
tidysweepsoftware@gmail.com. More apps: [tidysweepsoftware.com](https://tidysweepsoftware.com).

StyleFrames is licensed under the [Apache License 2.0](LICENSE). FFmpeg, yt-dlp and the other parts it uses have their own
licences, listed in [THIRD-PARTY-NOTICES.txt](setup/THIRD-PARTY-NOTICES.txt).
