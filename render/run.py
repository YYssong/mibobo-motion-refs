"""Render previews for one source:  python render/run.py <hyperframes|remocn|snapcn|remotion-bits>

Needs the source repository checked out at $SRC_DIR (with dependencies installed, see the workflow).
Only items that are new or whose source files changed since the last render are rendered.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import common as c

SRC = Path(__import__("os").environ.get("SRC_DIR", "src"))
HERE = Path(__file__).resolve().parent
HF_VERSION = "0.8.221"  # tested; bump after checking a few renders


def git_lines(*args):
    p = subprocess.run(["git", *args], cwd=SRC, capture_output=True, text=True, timeout=120)
    return p.stdout.splitlines() if p.returncode == 0 else []


def tree_versions(*dirs):
    """{entry path: short git object id} for the direct children of each dir."""
    out = {}
    for d in dirs:
        args = ("ls-tree", "HEAD") if d in ("", ".") else ("ls-tree", "HEAD", d.rstrip("/") + "/")
        for line in git_lines(*args):
            meta, path = line.split("\t", 1)
            out[path] = meta.split()[2][:10]
    return out


def todo(items, version_of):
    man, picked = c.manifest(), []
    for it in items:
        v = version_of(it)
        if v and c.needs_render(it["id"], v, man):
            picked.append((it, v))
    mine = picked[c.SHARD_INDEX :: c.SHARD_COUNT]
    print(f"{len(picked)} of {len(items)} need a preview; shard {c.SHARD_INDEX}/{c.SHARD_COUNT} takes {len(mine)} (limit {c.MAX_RENDERS})")
    return mine[: c.MAX_RENDERS]


def finish(it, v, raw, ok, info, results, source):
    if ok:
        ok, info = c.make_preview(raw, source, it["name"])
    results[it["id"]] = {"v": v, "ok": ok, **(info if ok else {"error": str(info)[-300:]})}
    print(("OK  " if ok else "FAIL") + f" {it['name']}" + ("" if ok else f": {str(info)[-160:]}"), flush=True)


def hyperframes():
    dirs = {"block": "registry/blocks", "component": "registry/components", "example": "registry/examples"}
    versions = tree_versions(*dirs.values())
    picked, results = todo(c.catalog_items("hyperframes"), lambda it: versions.get(f"{dirs[it['kind']]}/{it['name']}")), {}
    tmp = Path(tempfile.mkdtemp())

    def one(pair):
        it, v = pair
        if c.out_of_time():
            return
        d = SRC / dirs[it["kind"]] / it["name"]
        args = ["npx", "-y", f"hyperframes@{HF_VERSION}", "render", str(d)]
        if it["kind"] != "example":
            args += ["-c", f"{it['name']}.html" if it["kind"] == "block" else "demo.html"]
        raw = tmp / f"{it['name']}.mp4"
        ok, out = c.sh(args + ["--quality", "draft", "--output", str(raw), "--quiet"], timeout=240)
        finish(it, v, raw, ok and raw.exists(), out, results, "hyperframes")
        raw.unlink(missing_ok=True)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(one, picked))
    c.write_results("hyperframes", results)


def remocn():
    names = set(re.findall(r'^\s+"?([a-z0-9-]+)"?: \{', (SRC / "registry" / "__index__.tsx").read_text("utf-8"), re.M))
    versions = tree_versions(*[f"registry/{d.name}" for d in (SRC / "registry").iterdir() if d.is_dir() and not d.name.startswith("__")])

    def version_of(it):
        m = re.search(r"/tree/main/(registry/[^/]+/[^/]+)$", it["url"])
        return versions.get(m.group(1)) if m and it["name"] in names else None

    picked, results = todo(c.catalog_items("remocn"), version_of), {}
    if not picked:
        return c.write_results("remocn", results)
    shutil.copy(HERE / "remocn-root.tsx", SRC / "src/remotion/mibobo-preview-root.tsx")
    shutil.copy(HERE / "remocn-config.ts", SRC / "remotion.mibobo.config.ts")
    bundle = Path(tempfile.mkdtemp()) / "bundle"
    ok, out = c.sh(["npx", "remotion", "bundle", "src/remotion/mibobo-preview-root.tsx", "--config", "remotion.mibobo.config.ts", "--out-dir", str(bundle)], timeout=900, cwd=SRC)
    if not ok:
        sys.exit(f"remocn bundle failed:\n{out}")
    for it, v in picked:
        if c.out_of_time():
            break
        raw = bundle.parent / f"{it['name']}.mp4"
        # remocn compositions are 1280x720; 0.75 gives the 960 px the zoom window needs.
        ok, out = c.sh(["npx", "remotion", "render", str(bundle), it["name"], str(raw), "--props", json.dumps({"names": [it["name"]]}),
                        "--scale=0.75", "--concurrency=2", "--timeout=60000", "--log=error"], timeout=300, cwd=SRC)
        finish(it, v, raw, ok and raw.exists(), out, results, "remocn")
        raw.unlink(missing_ok=True)
    c.write_results("remocn", results)


def snapcn():
    official = json.loads((SRC / "lib" / "demo-manifest.json").read_text("utf-8"))
    names = set(re.findall(r'^\s+"?([a-z0-9-]+)"?: \{', (SRC / "registry" / "__index__.tsx").read_text("utf-8"), re.M))
    versions = tree_versions("registry/snap-cn")

    def version_of(it):
        if it["name"] in official:
            return "o-" + official[it["name"]][:8]
        return versions.get(f"registry/snap-cn/{it['name']}") if it["name"] in names else None

    picked, results, tmp = todo(c.catalog_items("snapcn"), version_of), {}, Path(tempfile.mkdtemp())
    to_render = []
    for it, v in picked:
        if not v.startswith("o-"):
            to_render.append((it, v))
            continue
        raw = tmp / f"{it['name']}.mp4"  # snapcn's own rendered demo
        try:
            req = urllib.request.Request(f"https://media.snapcn.dev/demos/{it['name']}.mp4?v={official[it['name']]}", headers={"User-Agent": "mibobo-motion-refs"})
            raw.write_bytes(urllib.request.urlopen(req, timeout=60).read())
            finish(it, v, raw, True, {}, results, "snapcn")
        except Exception as e:
            finish(it, v, raw, False, f"download: {e}", results, "snapcn")
    if to_render:
        shutil.copy(HERE / "snapcn-render-many.mts", SRC / "scripts/dev/mibobo-render-many.mts")
        ok, out = c.sh(["node", "scripts/dev/mibobo-render-many.mts", str(tmp), *[it["name"] for it, _ in to_render]], timeout=3600, cwd=SRC)
        for it, v in to_render:
            raw = tmp / f"{it['name']}.mp4"
            line = next((l for l in out.splitlines() if l.split(" ")[1:2] == [it["name"]]), "no output")
            finish(it, v, raw, raw.exists(), line, results, "snapcn")
    c.write_results("snapcn", results)


def remotion_bits():
    blobs = {line.split("\t", 1)[1]: line.split()[2][:10] for line in git_lines("ls-tree", "-r", "HEAD", "docs/src/bits/examples/")}

    def rel(it):
        m = re.search(r"/blob/master/(docs/src/bits/examples/.+\.tsx)$", it["url"])
        return m.group(1) if m else None

    picked, results = todo(c.catalog_items("remotion-bits"), lambda it: blobs.get(rel(it) or "")), {}
    if not picked:
        return c.write_results("remotion-bits", results)
    ids = {it["id"]: re.sub(r"[^a-zA-Z0-9-]", "-", it["name"]) for it, _ in picked}
    lines = ['import React from "react";', 'import { Composition, registerRoot } from "remotion";']
    lines += [f'import * as m{i} from "../../{rel(it)[:-4]}";' for i, (it, _) in enumerate(picked)]
    lines += ["const items = [" + ", ".join(f'["{ids[it["id"]]}", m{i}]' for i, (it, _) in enumerate(picked)) + "] as const;",
              "const Root = () => <>{items.map(([id, m]: any) => <Composition key={id} id={id} component={m.Component} "
              "durationInFrames={Math.min(m.metadata?.duration ?? 120, 300)} fps={30} width={m.metadata?.width ?? 1920} height={m.metadata?.height ?? 1080} />)}</>;",
              "registerRoot(Root);"]
    demo = SRC / "demo"
    (demo / "src" / "mibobo-root.tsx").write_text("\n".join(lines) + "\n", "utf-8")
    shutil.copy(HERE / "bits-config.ts", demo / "remotion.mibobo.config.ts")
    bundle = Path(tempfile.mkdtemp()) / "bundle"
    ok, out = c.sh(["npx", "remotion", "bundle", "src/mibobo-root.tsx", "--config", "remotion.mibobo.config.ts", "--out-dir", str(bundle)], timeout=900, cwd=demo)
    if not ok:
        sys.exit(f"remotion-bits bundle failed:\n{out}")
    for it, v in picked:
        if c.out_of_time():
            break
        raw = bundle.parent / f"{ids[it['id']]}.mp4"
        ok, out = c.sh(["npx", "remotion", "render", str(bundle), ids[it["id"]], str(raw), "--scale=0.5", "--concurrency=2", "--timeout=60000", "--log=error"], timeout=240, cwd=demo)
        finish(it, v, raw, ok and raw.exists(), out, results, "remotion-bits")
        raw.unlink(missing_ok=True)
    c.write_results("remotion-bits", results)


def hyperframes_launches():
    versions = tree_versions(".")

    def version_of(it):
        d = SRC / it["name"]
        if not d.is_dir():
            return None
        if (d / "index.html").exists() or any(d.glob("*.mp4")):
            return versions.get(it["name"])
        return None

    picked, results, tmp = todo(c.catalog_items("hyperframes-launches"), version_of), {}, Path(tempfile.mkdtemp())
    for it, v in picked:
        if c.out_of_time():
            break
        d = SRC / it["name"]
        c.sh(["git", "lfs", "pull", f"--include={it['name']}/**"], timeout=240, cwd=SRC)
        mp4s = [p for p in sorted(d.glob("*.mp4")) if p.stat().st_size > 100_000]
        if mp4s:
            finish(it, v, mp4s[0], True, {}, results, "hyperframes-launches")
            continue
        raw = tmp / f"{it['name']}.mp4"
        ok, out = c.sh(["npx", "-y", f"hyperframes@{HF_VERSION}", "render", str(d), "--quality", "draft", "--output", str(raw), "--quiet"], timeout=300)
        finish(it, v, raw, ok and raw.exists(), out, results, "hyperframes-launches")
        raw.unlink(missing_ok=True)
    c.write_results("hyperframes-launches", results)


def html_video():
    versions = tree_versions("templates")

    def version_of(it):
        return versions.get(f"templates/{it['name']}") if (SRC / "templates" / it["name"] / "source" / "index.html").exists() else None

    picked, results, tmp = todo(c.catalog_items("html-video"), version_of), {}, Path(tempfile.mkdtemp())

    def one(pair):
        it, v = pair
        if c.out_of_time():
            return
        d = SRC / "templates" / it["name"] / "source"
        raw = tmp / f"{it['name']}.mp4"
        ok, out = c.sh(["npx", "-y", f"hyperframes@{HF_VERSION}", "render", str(d), "--quality", "draft", "--output", str(raw), "--quiet"], timeout=240)
        finish(it, v, raw, ok and raw.exists(), out, results, "html-video")
        raw.unlink(missing_ok=True)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(one, picked))
    c.write_results("html-video", results)


def rve_templates():
    versions = tree_versions("templates")
    picked, results = todo(c.catalog_items("rve-templates"), lambda it: versions.get(f"templates/{it['name']}.tsx")), {}
    if not picked:
        return c.write_results("rve-templates", results)
    # Two templates import next/image; shim it to plain <img> so webpack bundles cleanly without Next.js.
    shim_dir = SRC / "node_modules" / "next"
    shim_dir.mkdir(parents=True, exist_ok=True)
    (shim_dir / "image.js").write_text('const React = require("react"); module.exports = function Image({ fill, priority, unoptimized, ...p }) { return React.createElement("img", p); };\n', "utf-8")
    allowed = {"react", "remotion", "next/image"}
    bundleable = []
    for it, v in picked:
        txt = (SRC / "templates" / f"{it['name']}.tsx").read_text("utf-8", errors="ignore")
        bad = [m for m in re.findall(r'from\s+["\']([^"\']+)["\']', txt) if m not in allowed]
        if bad:
            results[it["id"]] = {"v": v, "ok": False, "error": f"unsupported imports: {', '.join(bad)}"}
        else:
            bundleable.append((it, v))
    if not bundleable:
        return c.write_results("rve-templates", results)
    entry_dir = SRC / "mibobo-preview"
    entry_dir.mkdir(exist_ok=True)
    lines = ['import React from "react";', 'import { Composition, registerRoot } from "remotion";']
    lines += [f'import C{i} from "../templates/{it["name"]}";' for i, (it, _) in enumerate(bundleable)]
    lines += [
        "const items = [" + ", ".join(f'["{it["name"]}", C{i}]' for i, (it, _) in enumerate(bundleable)) + "] as const;",
        'const Root = () => <>{items.map(([id, Comp]: any) => <Composition key={id} id={id} component={Comp} durationInFrames={90} fps={30} width={960} height={540} />)}</>;',
        "registerRoot(Root);",
    ]
    (entry_dir / "root.tsx").write_text("\n".join(lines) + "\n", "utf-8")
    if not (SRC / "tsconfig.json").exists():
        (SRC / "tsconfig.json").write_text(json.dumps({"compilerOptions": {"target": "ES2020", "module": "ESNext", "moduleResolution": "bundler", "jsx": "react-jsx", "esModuleInterop": True, "skipLibCheck": True}}), "utf-8")
    bundle = Path(tempfile.mkdtemp()) / "bundle"
    ok, out = c.sh(["npx", "remotion", "bundle", "mibobo-preview/root.tsx", "--out-dir", str(bundle)], timeout=900, cwd=SRC)
    if not ok:
        sys.exit(f"rve-templates bundle failed:\n{out}")
    for it, v in bundleable:
        if c.out_of_time():
            break
        raw = bundle.parent / f"{it['name']}.mp4"
        ok, out = c.sh(["npx", "remotion", "render", str(bundle), it["name"], str(raw), "--concurrency=2", "--timeout=60000", "--log=error"], timeout=240, cwd=SRC)
        finish(it, v, raw, ok and raw.exists(), out, results, "rve-templates")
        raw.unlink(missing_ok=True)
    c.write_results("rve-templates", results)


def editor_pro_max():
    src_hash = (git_lines("rev-parse", "HEAD:src") or [""])[0][:10]
    has_video = (SRC / "assets" / "video.mp4").exists()

    def version_of(it):
        if it["name"] in ("TalkingHeadEdit", "PodcastClip") and not has_video:
            return None
        return src_hash or None

    picked, results = todo(c.catalog_items("editor-pro-max"), version_of), {}
    if not picked:
        return c.write_results("editor-pro-max", results)
    bundle = Path(tempfile.mkdtemp()) / "bundle"
    ok, out = c.sh(["npx", "remotion", "bundle", "src/index.ts", "--out-dir", str(bundle)], timeout=900, cwd=SRC)
    if not ok:
        sys.exit(f"editor-pro-max bundle failed:\n{out}")
    for it, v in picked:
        if c.out_of_time():
            break
        raw = bundle.parent / f"{it['name']}.mp4"
        ok, out = c.sh(["npx", "remotion", "render", str(bundle), it["name"], str(raw), "--scale=0.5", "--concurrency=2", "--timeout=60000", "--log=error"], timeout=300, cwd=SRC)
        finish(it, v, raw, ok and raw.exists(), out, results, "editor-pro-max")
        raw.unlink(missing_ok=True)
    c.write_results("editor-pro-max", results)


if __name__ == "__main__":
    {
        "hyperframes": hyperframes,
        "hyperframes-launches": hyperframes_launches,
        "html-video": html_video,
        "rve-templates": rve_templates,
        "editor-pro-max": editor_pro_max,
        "remocn": remocn,
        "snapcn": snapcn,
        "remotion-bits": remotion_bits,
    }[sys.argv[1]]()
