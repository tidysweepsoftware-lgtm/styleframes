"""Opens the real StyleFrames window with test settings, never your own, and a port to drive it from drive.mjs.

    .venv\\Scripts\\python.exe tests\\run_test_window.py

Everything it makes goes to tests\\work (safe to delete). A file dialog cannot be filled in from outside, so two
extra calls exist only here: test_add(path) adds a video to Screenshots, test_scripts(path) reads a video's speech.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")
os.environ["APPDATA"] = os.path.join(WORK, "appdata")  # before the app is loaded: it reads its settings from here
sys.path.insert(0, os.path.dirname(HERE))

import webview  # noqa: E402
import styleframes as app  # noqa: E402

os.makedirs(os.path.dirname(app.SETTINGS_FILE), exist_ok=True)
for name in ("scripts", "pictures", "videos"):
    os.makedirs(os.path.join(WORK, name), exist_ok=True)
if not os.path.exists(app.SETTINGS_FILE):
    with open(app.SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump({"scripts_out": os.path.join(WORK, "scripts"), "out": os.path.join(WORK, "pictures"), "dl_out": os.path.join(WORK, "videos")}, f)
app.Api.test_add = lambda self, p: (self._add([p]), self.state())[1]
app.Api.test_scripts = lambda self, p: self._enqueue([(p, os.path.basename(p), True)])
webview.settings["REMOTE_DEBUGGING_PORT"] = 9333
app.main()
