"""Item-level sources: registries that list individual blocks / components / templates."""
from concurrent.futures import ThreadPoolExecutor
import re

from net import get_json, gh, raw, raw_text


def _item(source, name, kind, framework, title, desc, url, **extra):
    return {
        "id": f"{source}:{name}",
        "source": source,
        "name": name,
        "kind": kind,
        "framework": framework,
        "title": title or name,
        "desc": (desc or "").strip(),
        "url": url,
        **{k: v for k, v in extra.items() if v not in (None, "", [])},
    }


def hyperframes():
    repo = "heygen-com/hyperframes"
    index = raw(repo, "main", "registry/registry.json")["items"]
    dirs = {"hyperframes:block": ("blocks", "block"), "hyperframes:component": ("components", "component"), "hyperframes:example": ("examples", "example")}

    def one(entry):
        type_dir, kind = dirs[entry["type"]]
        name = entry["name"]
        meta = raw(repo, "main", f"registry/{type_dir}/{name}/registry-item.json")
        dims = meta.get("dimensions") or {}
        install = f"npx hyperframes init my-video --example {name}" if kind == "example" else f"npx hyperframes add {name}"
        return _item(
            "hyperframes", name, kind, "hyperframes", meta.get("title"), meta.get("description"),
            f"https://github.com/{repo}/tree/main/registry/{type_dir}/{name}",
            tags=meta.get("tags"), author=meta.get("author"), duration=meta.get("duration"),
            size=f"{dims['width']}x{dims['height']}" if dims.get("width") else None, install=install,
        )

    known = [e for e in index if e.get("type") in dirs]
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(one, known))


def _shadcn_items(source, repo, branch, path, kind, framework, skip_types, tag=None, item_dir=None):
    data = raw(repo, branch, path)
    out = []
    for it in data.get("items", []):
        if it.get("type") in skip_types:
            continue
        if item_dir:
            url = f"https://github.com/{repo}/tree/{branch}/{item_dir}/{it['name']}"
        else:
            files = it.get("files") or []
            rel = (files[0].get("relativePath") or files[0].get("path")) if files else None
            url = f"https://github.com/{repo}/blob/{branch}/{rel}" if rel else f"https://github.com/{repo}"
        tags = list(it.get("categories") or it.get("tags") or []) + ([tag] if tag else [])
        out.append(_item(source, it["name"], kind, framework, it.get("title"), it.get("description"), url, tags=tags))
    return out


def remocn():
    repo, items = "Remocn/remocn", []
    for sub, kind, tag in [("remocn", "component", None), ("remocn-templates", "template", None), ("remocn-ui", "component", "ui"), ("remocn-icons", "icon", "icon")]:
        items += _shadcn_items("remocn", repo, "main", f"registry/{sub}/registry.json", kind, "remotion", {"registry:lib"}, tag, item_dir=f"registry/{sub}")
    return items


def snapcn():
    # public/r/registry.json also lists the paid "pro" components, whose code is not public:
    # keep only the ones that ship a public/r/<name>.json.
    tree = gh("repos/shadcn-labs/snapcn/git/trees/HEAD", recursive="1")["tree"]
    free = {p["path"][len("public/r/"):-5] for p in tree if p["path"].startswith("public/r/") and p["path"].endswith(".json")}
    items = _shadcn_items("snapcn", "shadcn-labs/snapcn", "main", "public/r/registry.json", "component", "remotion", {"registry:lib"}, item_dir="registry/snap-cn")
    return [it for it in items if it["name"] in free]


def remotion_bits():
    items = _shadcn_items("remotion-bits", "av/remotion-bits", "master", "registry.json", "component", "remotion", {"util", "hook"})
    for it in items:
        it["install"] = "npm install remotion-bits"
    return items


def remotion_templates():
    """Official templates: public remotion-dev repos named template-*."""
    out, page = [], 1
    while True:
        repos = gh("orgs/remotion-dev/repos", type="public", per_page=100, page=page)
        for r in repos:
            if r["name"].startswith("template-") and not r["archived"]:
                name = r["name"].removeprefix("template-")
                out.append(_item(
                    "remotion-templates", name, "template", "remotion", name, r.get("description"), r["html_url"],
                    stars=r["stargazers_count"], license=(r.get("license") or {}).get("spdx_id"),
                    updated=r.get("pushed_at"), repo=r["full_name"],
                ))
        if len(repos) < 100:
            return out
        page += 1


def npm_license(pkg):
    try:
        return get_json(f"https://registry.npmjs.org/{pkg}/latest").get("license")
    except Exception:
        return None


def _parse_simple_yaml(text):
    """Minimal YAML subset parser (stdlib only) for html-video template.html-video.yaml."""
    out, lines, i = {}, text.splitlines(), 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^([a-zA-Z0-9_]+):\s*(.*)$", line)
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if val in (">", "|", ">-", "|-"):
            buf = []
            i += 1
            while i < len(lines) and (lines[i].startswith("  ") or not lines[i].strip()):
                buf.append(lines[i].strip())
                i += 1
            out[key] = " ".join(x for x in buf if x).strip()
            continue
        if val.startswith("[") and val.endswith("]"):
            out[key] = [x.strip().strip("\"'") for x in val[1:-1].split(",") if x.strip()]
        else:
            out[key] = val.strip("\"'")
        i += 1
    return out


def hyperframes_launches():
    """HeyGen's official open-source HyperFrames launch films (Apache-2.0)."""
    repo = "heygen-com/hyperframes-launches"
    readme = raw_text(repo, "main", "README.md")
    rows = re.findall(r"^\|\s*([^|]+?)\s*\|\s*\[`([^/`]+)/`\]\(\./([^)]+)\)\s*\|", readme, re.M)

    def one(row):
        title, name, _ = row
        try:
            meta = raw(repo, "main", f"{name}/meta.json")
        except Exception:
            meta = {}
        res = meta.get("resolution") or {}
        desc = (meta.get("description") or "").strip() or f"HeyGen official HyperFrames launch film template: {title}"
        return _item(
            "hyperframes-launches", name, "template", "hyperframes", title.strip(), desc,
            f"https://github.com/{repo}/tree/main/{name}",
            tags=["launch", "promo", "self-media"],
            duration=meta.get("duration"),
            size=f"{res['width']}x{res['height']}" if res.get("width") else None,
            license="Apache-2.0",
        )

    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(one, rows))


def html_video():
    """nexu-io/html-video: 20+ HyperFrames HTML/CSS video templates for creators (Apache-2.0)."""
    repo = "nexu-io/html-video"
    entries = gh(f"repos/{repo}/contents/templates")
    dirs = [e["name"] for e in entries if e.get("type") == "dir"]

    def one(name):
        try:
            meta = _parse_simple_yaml(raw_text(repo, "main", f"templates/{name}/template.html-video.yaml"))
        except Exception:
            return None
        tags = list(meta.get("tags") or [])
        for extra_tag in (meta.get("category"), meta.get("subcategory")):
            if extra_tag and extra_tag not in tags:
                tags.append(extra_tag)
        return _item(
            "html-video", name, "template", "hyperframes",
            meta.get("name") or name,
            meta.get("description") or "",
            f"https://github.com/{repo}/tree/main/templates/{name}",
            tags=tags,
            license="Apache-2.0",
        )

    with ThreadPoolExecutor(8) as pool:
        return [it for it in pool.map(one, dirs) if it]


def rve_templates():
    """reactvideoeditor/remotion-templates: 81 MIT Remotion video templates."""
    repo = "reactvideoeditor/remotion-templates"
    readme = raw_text(repo, "main", "README.md")
    cat, out = None, []
    for line in readme.splitlines():
        hm = re.match(r"^###\s+(.+?)(?:\s*\(\d+\))?\s*$", line)
        if hm:
            cat = hm.group(1).strip()
            continue
        rm = re.match(r"^\|\s*([^|]+?)\s*\|\s*`([^`]+\.tsx)`\s*\|\s*([^|]+?)\s*\|$", line)
        if not rm:
            continue
        title, fname, desc = rm.group(1).strip(), rm.group(2).strip(), rm.group(3).strip()
        name = fname.removesuffix(".tsx")
        out.append(_item(
            "rve-templates", name, "template", "remotion", title, desc,
            f"https://github.com/{repo}/blob/main/templates/{fname}",
            tags=[cat] if cat else [],
            size="960x540", duration=3, license="MIT",
        ))
    return out


_EPM_DESC = {
    "Showcase": "Multi-scene product showcase motion video template with smooth transitions.",
    "TikTok": "9:16 vertical short-form video template for TikTok / Douyin with hook, body, and CTA.",
    "InstagramReel": "9:16 vertical Reels video template with bold headline, subtext, and brand badge.",
    "YouTubeShort": "9:16 YouTube Shorts vertical video template with animated title and subtitle.",
    "Presentation": "Multi-slide explainer presentation video template for knowledge and tutorial videos.",
    "Testimonial": "Customer review and quote card video template with author attribution.",
    "Announcement": "Product launch and feature announcement video template with pre-title and CTA.",
    "BeforeAfter": "Before-and-after visual comparison demo video template.",
    "TalkingHeadEdit": "Talking-head creator editing template with bold animated captions and silence cuts.",
    "PodcastClip": "9:16 vertical podcast highlight clip template with synchronized bold captions.",
}


def editor_pro_max():
    """Hainrixz/editor-pro-max: MIT self-media Remotion video templates (TikTok, Reels, Shorts, Podcast, Explainer)."""
    repo = "Hainrixz/editor-pro-max"
    root = raw_text(repo, "main", "src/Root.tsx")
    imports = dict(re.findall(r'import\s+\{(\w+)\}\s+from\s+"(\.[^"]+)"', root))
    folder, out = "Templates", []
    for m in re.finditer(r'<Folder\s+name="([^"]+)"|<Composition\s+([^>]+)/>', root, re.S):
        if m.group(1):
            folder = m.group(1)
            continue
        attrs = m.group(2)
        cid = re.search(r'id="([^"]+)"', attrs)
        comp = re.search(r'component=\{(\w+)\}', attrs)
        frames = re.search(r'durationInFrames=\{(\d+)\}', attrs)
        fps = re.search(r'fps=\{(\d+)\}', attrs)
        w = re.search(r'width=\{(\d+)\}', attrs)
        h = re.search(r'height=\{(\d+)\}', attrs)
        if not cid:
            continue
        name = cid.group(1)
        rel = imports.get(comp.group(1), "") if comp else ""
        url = f"https://github.com/{repo}/blob/main/src/{rel.removeprefix('./')}.tsx" if rel else f"https://github.com/{repo}"
        dur = round(int(frames.group(1)) / int(fps.group(1)), 1) if frames and fps else None
        size = f"{w.group(1)}x{h.group(1)}" if w and h else None
        out.append(_item(
            "editor-pro-max", name, "template", "remotion", name,
            _EPM_DESC.get(name, f"{folder} Remotion video template: {name}"),
            url, tags=[folder.lower(), "self-media"], duration=dur, size=size, license="MIT",
        ))
    return out
