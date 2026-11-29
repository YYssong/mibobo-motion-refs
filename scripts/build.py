"""Build data/motion-refs.json: every Remotion / HyperFrames example we can find, de-duplicated, with source links.

Run daily by .github/workflows/daily.yml. A source that fails keeps yesterday's items; if the catalog
would shrink by more than a third, nothing is written and the run fails so someone looks at it.
"""
import json
import os
import sys
import time
from pathlib import Path

import sources_registry as reg
import sources_repos as repos
import translate

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "motion-refs.json"
ZH_CACHE = ROOT / "data" / "zh-cache.json"

SOURCES = {
    "hyperframes": {"name": "HyperFrames registry", "url": "https://github.com/heygen-com/hyperframes", "license": "Apache-2.0", "fn": reg.hyperframes},
    "hyperframes-launches": {"name": "HyperFrames 官方宣传片", "url": "https://github.com/heygen-com/hyperframes-launches", "license": "Apache-2.0", "fn": reg.hyperframes_launches},
    "html-video": {"name": "html-video 模板库", "url": "https://github.com/nexu-io/html-video", "license": "Apache-2.0", "fn": reg.html_video},
    "editor-pro-max": {"name": "Editor Pro Max 自媒体模板", "url": "https://github.com/Hainrixz/editor-pro-max", "license": "MIT", "fn": reg.editor_pro_max},
    "rve-templates": {"name": "RVE Remotion 模板库", "url": "https://github.com/reactvideoeditor/remotion-templates", "license": "MIT", "fn": reg.rve_templates},
    "remotion-templates": {"name": "Remotion 官方模板", "url": "https://www.remotion.dev/templates", "license": None, "fn": reg.remotion_templates},
    "remocn": {"name": "remocn", "url": "https://github.com/Remocn/remocn", "license": "MIT", "fn": reg.remocn},
    "snapcn": {"name": "snapcn", "url": "https://github.com/shadcn-labs/snapcn", "license": "MIT", "fn": reg.snapcn},
    "remotion-bits": {"name": "Remotion Bits", "url": "https://github.com/av/remotion-bits", "license": "npm:remotion-bits", "fn": reg.remotion_bits},
    "github": {"name": "GitHub 社区项目", "url": "https://github.com/topics/remotion", "license": None, "fn": repos.search_repos},
    "awesome-remotion": {"name": "awesome-remotion", "url": "https://github.com/jacksonwuu/awesome-remotion", "license": "CC0-1.0", "fn": None},
    "lottiefiles": {"name": "LottieFiles", "url": "https://lottiefiles.com", "license": None, "fn": lambda: list(repos.STATIC_RESOURCES)},
}


def norm_url(u):
    u = u.lower().split("#")[0].rstrip("/")
    return u.replace("://www.", "://").replace("http://", "https://")


def load(path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except (FileNotFoundError, ValueError):
        return default


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prev = load(OUT, {"items": []})
    prev_by_source = {}
    for it in prev["items"]:
        prev_by_source.setdefault(it["source"], []).append(it)

    items, status = [], {}
    for sid, src in SOURCES.items():
        if src["fn"] is None:
            continue
        print(f"source {sid}...", file=sys.stderr, flush=True)
        try:
            got = src["fn"]()
            status[sid] = {"ok": True, "count": len(got)}
        except Exception as e:
            got = prev_by_source.get(sid, [])
            status[sid] = {"ok": False, "count": len(got), "error": str(e)[:200]}
            print(f"source {sid} failed, keeping {len(got)} old items: {e}", file=sys.stderr)
        items += got

    # awesome-remotion needs to know which repos are already in, so it runs after GitHub search.
    try:
        known = {it["name"].lower() for it in items if it["kind"] == "repo"} | {it["repo"].lower() for it in items if it.get("repo")}
        a_repos, a_links = repos.awesome_remotion(known)
        items += a_repos + a_links
        status["awesome-remotion"] = {"ok": True, "count": len(a_repos) + len(a_links)}
    except Exception as e:
        old = [it for it in prev["items"] if it.get("via") == "awesome-remotion" or it["source"] == "awesome-remotion"]
        items += old
        status["awesome-remotion"] = {"ok": False, "count": len(old), "error": str(e)[:200]}

    # De-duplicate. 1) Same id, or same link reached through two sources (first source wins).
    seen_ids, seen_urls, unique = set(), set(), []
    for it in items:
        u = norm_url(it["url"])
        if it["id"] in seen_ids or u in seen_urls:
            continue
        seen_ids.add(it["id"])
        seen_urls.add(u)
        unique.append(it)
    # 2) A link-only entry (website, template page) for something already listed as a template or repo.
    templates = {it["name"].lower() for it in unique if it["kind"] == "template"}
    repo_titles = {it["title"].lower() for it in unique if it["kind"] in ("repo", "template")}
    unique = [
        it for it in unique
        if it["kind"] != "resource"
        or not (norm_url(it["url"]).rsplit("/", 1)[-1] in templates and "/templates/" in it["url"])
        and it["title"].lower() not in repo_titles
    ]
    # 3) The same effect in two registries. Same framework: keep the first. Other framework: one card, both versions.
    first_by_title, merged = {}, []
    for it in unique:
        if it["kind"] in ("repo", "resource"):
            merged.append(it)
            continue
        key = it["title"].lower()
        first = first_by_title.get(key)
        if first is None:
            first_by_title[key] = it
            merged.append(it)
        elif first["source"] == it["source"]:
            merged.append(it)  # e.g. two different HyperFrames items that share a title
        elif first["framework"] != it["framework"] and not any(a["framework"] == it["framework"] for a in first.get("alt", [])):
            first.setdefault("alt", []).append({k: it[k] for k in ("source", "name", "framework", "url", "install") if it.get(k)})
    dropped = len(items) - len(merged)
    unique = merged

    if prev["items"] and len(unique) < len(prev["items"]) * 2 / 3:
        print(f"catalog would shrink from {len(prev['items'])} to {len(unique)}; not writing", file=sys.stderr)
        return 1

    if SOURCES["remotion-bits"]["license"].startswith("npm:"):
        SOURCES["remotion-bits"]["license"] = reg.npm_license("remotion-bits")

    cache = load(ZH_CACHE, {})
    translated, pending = translate.apply(unique, cache)
    ZH_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0, sort_keys=True) + "\n", "utf-8")

    unique.sort(key=lambda it: (it["source"] != "hyperframes" and it["kind"] != "template", -(it.get("stars") or 0), it["source"], it["name"].lower()))
    out = {
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "minStars": repos.MIN_STARS,
        "sources": [{"id": sid, "name": s["name"], "url": s["url"], "license": s["license"], **status.get(sid, {})} for sid, s in SOURCES.items()],
        "items": unique,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")
    print(f"{len(unique)} items ({dropped} duplicates removed), translated {translated}, untranslated {pending}")
    print(json.dumps(status, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
