"""Upgrade existing preview JPG posters on the previews branch to crisp 960 px from existing *.hd.mp4."""
from concurrent.futures import ThreadPoolExecutor
import json
import sys
import time
from pathlib import Path

import common as c


def main(previews_dir):
    root = Path(previews_dir)
    man_path = root / "manifest.json"
    man = json.loads(man_path.read_text("utf-8"))
    items = man.get("items", {})
    todo = [
        (k, v)
        for k, v in items.items()
        if v.get("pv", 1) < c.POSTER_VERSION and v.get("hd") and (root / v["hd"]).exists()
    ]
    print(f"Upgrading {len(todo)} / {len(items)} posters to {c.HD_WIDTH}px (pv={c.POSTER_VERSION})", flush=True)

    def one(pair):
        k, v = pair
        hd = root / v["hd"]
        jpg = root / v["jpg"]
        tmp = jpg.with_suffix(".new.jpg")
        ok = c.extract_poster(hd, tmp)
        if ok and tmp.exists():
            tmp.replace(jpg)
            return k, True
        tmp.unlink(missing_ok=True)
        return k, False

    upgraded = 0
    with ThreadPoolExecutor(8) as pool:
        for k, ok in pool.map(one, todo):
            if ok:
                items[k]["pv"] = c.POSTER_VERSION
                upgraded += 1
    man["generatedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    man_path.write_text(json.dumps(man, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n", "utf-8")
    print(f"Done: {upgraded} upgraded, {len(todo) - upgraded} skipped", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
