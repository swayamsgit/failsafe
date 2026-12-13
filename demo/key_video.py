"""Cut the video from the real page.

The page is served in replay mode with ?capture=1: one browser instance walks
the recorded run frame by frame, draws each frame on its own canvas and posts
the pixels back. Same page the live monitor drives, stopped at each millisecond.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from failsafe.keyui import KeyServer  # noqa: E402

FPS = 15
CHROME = [
    "google-chrome", "--headless", "--disable-gpu", "--no-sandbox",
    "--hide-scrollbars", "--force-device-scale-factor=1.4",
    "--window-size=1600,1000", "--user-data-dir=/tmp/keyvideo-profile",
    "--disable-dev-shm-usage",
]


def main():
    record = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "demo", "key_run.json")
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO, "demo", "key.mp4")
    with open(record, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    end = max(e["t"] for e in data["events"]) + 2.0
    total = int(end * FPS) + 1
    frames = tempfile.mkdtemp(prefix="keyframes-")
    server = KeyServer(replay=record, port=0, capture_dir=frames).start()
    url = "http://127.0.0.1:%d/replay?capture=1&n=%d&fps=%d" % (server.port, total, FPS)
    print("capturing   %d frames at %d fps over %.1fs" % (total, FPS, end), flush=True)
    proc = subprocess.Popen(CHROME + [url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 240
    last, stalled = -1, 0
    while time.time() < deadline and server.captured < total:
        time.sleep(1.0)
        if server.captured == last:
            stalled += 1
            if stalled > 20:
                break
        else:
            stalled = 0
        last = server.captured
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    got = len([n for n in os.listdir(frames) if n.endswith(".png")])
    print("captured    %d frames" % got, flush=True)
    if got < 10:
        return 1
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
        "-i", os.path.join(frames, "f%04d.png"),
        "-vf", "scale=1600:1000:flags=lanczos",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
        "-movflags", "+faststart", out,
    ], check=True)
    print("wrote       %s" % out, flush=True)
    for label, ms in (("jam", 2500), ("turn", 5000), ("hold", 9000)):
        src = os.path.join(frames, "f%04d.png" % int(ms * FPS / 1000))
        dst = os.path.join(REPO, "demo", "key-%s.png" % label)
        if os.path.exists(src):
            shutil.copyfile(src, dst)
            print("still       %s" % dst, flush=True)
    server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
