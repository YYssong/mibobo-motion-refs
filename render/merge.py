"""Merge per-source render results into the previews branch checkout:  python render/merge.py <artifacts-dir>

<artifacts-dir>/<source>/ (or <source>.s<shard>/ for a sharded source) holds results.json plus <name>.mp4 / <name>.hd.mp4 / <name>.jpg from render/run.py.
Updates $PREVIEWS_DIR/manifest.json, copies the files in, and drops previews of items no longer in the catalog.
"""
import json
import shutil
import sys
import time
from pathlib import Path

import common as c


def main(art):
    man = c.manifest()
    man.setdefault("items", {})
    man.setdefault("failed", {})
    now = int(time.time())
    for src_dir in sorted(p for p in Path(art).iterdir() if p.is_dir()):
        res_file = src_dir / "results.json"
        if not res_file.exists():
            continue
        source = src_dir.name.split(".", 1)[0]  # "<source>" or "<source>.s<shard>"
        dest = c.PREVIEWS / source
        dest.mkdir(parents=True, exist_ok=True)
        for item_id, r in json.loads(res_file.read_text("utf-8")).items():
            name = item_id.split(":", 1)[1]
            if r["ok"]:
                for ext in ("mp4", "hd.mp4", "jpg"):
                    shutil.copy(src_dir / f"{name}.{ext}", dest / f"{name}.{ext}")
                man["items"][item_id] = {"v": r["v"], "mp4": f"{source}/{name}.mp4", "hd": f"{source}/{name}.hd.mp4", "jpg": f"{source}/{name}.jpg", "pv": c.POSTER_VERSION, "dur": r.get("dur")}
                man["failed"].pop(item_id, None)
            else:
                # Keep an older preview if there is one; just remember not to retry this version for a while.
                man["failed"][item_id] = {"v": r["v"], "error": r.get("error", "")[-300:], "at": now}

    live = {it["id"] for it in json.loads(c.CATALOG.read_text("utf-8"))["items"]}
    for item_id in [i for i in man["items"] if i not in live]:
        entry = man["items"].pop(item_id)
        for key in ("mp4", "hd", "jpg"):
            if entry.get(key):
                (c.PREVIEWS / entry[key]).unlink(missing_ok=True)
    man["failed"] = {k: v for k, v in man["failed"].items() if k in live}

    man["generatedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    (c.PREVIEWS / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n", "utf-8")
    print(f"manifest: {len(man['items'])} previews, {len(man['failed'])} failed")


if __name__ == "__main__":
    main(sys.argv[1])
