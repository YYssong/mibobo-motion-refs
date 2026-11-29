"""Shared preview helpers: what needs rendering, turning a raw render into a small preview, blank check."""
import json
import os
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "data" / "motion-refs.json"
# The previews branch is checked out here by the workflow (or empty on the first run).
PREVIEWS = Path(os.environ.get("PREVIEWS_DIR", ROOT / "previews"))
OUT = Path(os.environ.get("OUT_DIR", ROOT / "out"))
MAX_RENDERS = int(os.environ.get("MAX_RENDERS", "600"))
# SHARD="i/n": this job renders every n-th pending item starting at i, so a big backlog runs on n runners at once.
SHARD_INDEX, SHARD_COUNT = (int(x) for x in os.environ.get("SHARD", "0/1").split("/"))
RETRY_FAILED_DAYS = 14
# WIDTH: fallback small copy. HD_WIDTH: crisp copy used by both card small window and zoom window (never upscaled).
WIDTH, HD_WIDTH, MAX_SECONDS, MAX_SPEEDUP = 480, 960, 6.0, 2.5
POSTER_VERSION = 2
# Stop starting new renders after this many seconds, so a job always ends inside the runner's 6 h and
# the merge still gets what was done; the rest is picked up the next day.
DEADLINE = time.time() + float(os.environ.get("TIME_BUDGET", str(5 * 3600)))


def out_of_time():
    return time.time() > DEADLINE


def sh(cmd, timeout=240, cwd=None, env=None):
    """Run a command; return (ok, combined output tail)."""
    try:
        p = subprocess.run(cmd, cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True, text=True, timeout=timeout)
        return p.returncode == 0, (p.stdout + p.stderr)[-2000:]
    except subprocess.TimeoutExpired:
        return False, f"timeout after {timeout}s"


def catalog_items(source):
    return [it for it in json.loads(CATALOG.read_text("utf-8"))["items"] if it["source"] == source]


def manifest():
    try:
        return json.loads((PREVIEWS / "manifest.json").read_text("utf-8"))
    except FileNotFoundError:
        return {"items": {}, "failed": {}}


def needs_render(item_id, version, man):
    done = man["items"].get(item_id)
    if done and done["v"] == version and done.get("hd"):  # previews from before the HD copy are redone once
        return False
    failed = man["failed"].get(item_id)
    if failed and failed["v"] == version and time.time() - failed.get("at", 0) < RETRY_FAILED_DAYS * 86400:
        return False
    return True


def duration(path):
    ok, out = sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], 30)
    try:
        return float(out.strip().splitlines()[-1]) if ok else 0.0
    except (ValueError, IndexError):
        return 0.0


def _is_blank(jpg):
    """A frame with almost no brightness range is an empty render (nothing drawn, or a load failure)."""
    ok, out = sh(["ffprobe", "-v", "error", "-f", "lavfi", "-i", f"movie={jpg},signalstats", "-show_entries", "frame_tags=lavfi.signalstats.YMIN,lavfi.signalstats.YMAX", "-of", "json"], 30)
    if not ok:
        return False
    tags = json.loads(out[out.index("{"):]).get("frames", [{}])[0].get("tags", {})
    return float(tags.get("lavfi.signalstats.YMAX", 255)) - float(tags.get("lavfi.signalstats.YMIN", 0)) < 12


def _encode(raw, out, speed, scale, crf):
    return sh(["ffmpeg", "-loglevel", "error", "-y", "-i", str(raw), "-an", "-t", str(MAX_SECONDS),
               "-vf", f"setpts=PTS/{speed:.3f},scale={scale}:-2:flags=lanczos,fps=24",
               "-c:v", "libx264", "-crf", str(crf), "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], 180)


def extract_poster(video, jpg, shown=None):
    """Extract a crisp up-to-960 px JPG from the late part of the animation, skipping blank frames."""
    dur = shown if shown is not None else duration(video)
    if dur <= 0:
        return False
    for at in (0.7, 0.45, 0.9):  # poster: late in the animation, when most of it is on screen
        sh(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{dur * at:.2f}", "-i", str(video), "-frames:v", "1",
            "-vf", f"scale='min({HD_WIDTH},iw)':-2:flags=lanczos", "-q:v", "3", str(jpg)], 60)
        if jpg.exists() and not _is_blank(jpg):
            return True
    return False


def make_preview(raw, source, name):
    """raw mp4 -> OUT/<source>/<name>.mp4 (480 px), <name>.hd.mp4 (up to 960 px) and .jpg (up to 960 px).
    Both videos are <= 6 s: the whole animation, sped up at most 2.5x. Returns (ok, info)."""
    dst = OUT / source
    dst.mkdir(parents=True, exist_ok=True)
    dur = duration(raw)
    if dur <= 0:
        return False, "empty render"
    speed = min(max(dur / MAX_SECONDS, 1.0), MAX_SPEEDUP)
    mp4, hd, jpg = dst / f"{name}.mp4", dst / f"{name}.hd.mp4", dst / f"{name}.jpg"
    ok, out = _encode(raw, mp4, speed, WIDTH, 30)
    if ok:
        ok, out = _encode(raw, hd, speed, f"'min({HD_WIDTH},iw)'", 27)
    if not ok:
        return False, f"ffmpeg: {out[-200:]}"
    shown = min(dur, MAX_SECONDS * speed)
    if not extract_poster(raw, jpg, shown):
        for f in (mp4, hd, jpg):
            f.unlink(missing_ok=True)
        return False, "blank frames"
    return True, {"dur": round(min(dur / speed, MAX_SECONDS), 2), "speed": round(speed, 2), "bytes": mp4.stat().st_size + hd.stat().st_size + jpg.stat().st_size}


def write_results(source, results):
    """results: {item_id: {"v":..., "ok": bool, ...}} -> OUT/<source>/results.json for the merge job."""
    (OUT / source).mkdir(parents=True, exist_ok=True)
    (OUT / source / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), "utf-8")
    ok = sum(1 for r in results.values() if r["ok"])
    print(f"{source}: {ok} rendered, {len(results) - ok} failed")
