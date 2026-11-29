"""Repo-level sources: GitHub search and the awesome-remotion list."""
import os
import re

from net import gh, raw_text

MIN_STARS = int(os.environ.get("MIN_STARS", "20"))

# Repos already listed item by item from their registries; their repo card would be a duplicate.
LIBRARY_REPOS = {
    "heygen-com/hyperframes",
    "heygen-com/hyperframes-launches",
    "nexu-io/html-video",
    "reactvideoeditor/remotion-templates",
    "hainrixz/editor-pro-max",
    "remocn/remocn",
    "shadcn-labs/snapcn",
    "av/remotion-bits",
}

SEARCHES = [
    "topic:remotion",
    "topic:hyperframes",
    "remotion in:name,description",
    "hyperframes in:name,description",
]


def framework_of(text):
    t = text.lower()
    has_r, has_h = "remotion" in t, "hyperframes" in t
    if has_r and has_h:
        return "both"
    return "hyperframes" if has_h else "remotion" if has_r else None


def repo_item(r, via, fw=None):
    text = " ".join([r["full_name"], r.get("description") or "", " ".join(r.get("topics") or [])])
    fw = framework_of(text) or fw
    if fw is None:
        return None
    return {
        "id": f"repo:{r['full_name'].lower()}",
        "source": "github",
        "name": r["full_name"],
        "kind": "repo",
        "framework": fw,
        "title": r["name"],
        "desc": (r.get("description") or "").strip(),
        "url": r["html_url"],
        "stars": r["stargazers_count"],
        "license": (r.get("license") or {}).get("spdx_id") or None,
        "updated": r.get("pushed_at"),
        "tags": (r.get("topics") or [])[:8],
        "archived": r.get("archived") or None,
        "via": via,
    }


def search_repos():
    found = {}
    for q in SEARCHES:
        for page in range(1, 11):  # search API stops at 1000 results
            res = gh("search/repositories", q=f"{q} stars:>={MIN_STARS} fork:false", sort="stars", per_page=100, page=page)
            for r in res["items"]:
                key = r["full_name"].lower()
                if key in found or key in LIBRARY_REPOS or r["full_name"].startswith("remotion-dev/template-"):
                    continue
                item = repo_item(r, "github-search")
                if item:
                    found[key] = item
            if len(res["items"]) < 100:
                break
    return list(found.values())


AWESOME_SECTIONS = {"Templates", "Components", "Examples", "Full Projects", "Animation and Effects", "Text and Captions", "Case Studies"}
LINK = re.compile(r"^\s*[-*]\s+\[([^\]]+)\]\((https?://[^)\s]+)\)\s*[-–—:]?\s*(.*)$")
GH_REPO = re.compile(r"^https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?/?$")


def awesome_remotion(known_repo_keys):
    """Curated list (CC0). Returns (repo items, resource items); repos still need MIN_STARS."""
    text = raw_text("jacksonwuu/awesome-remotion", "main", "readme.md")
    section, repos, resources = None, [], []
    for line in text.splitlines():
        if line.startswith("#"):
            section = line.lstrip("#").strip()
            continue
        if section not in AWESOME_SECTIONS:
            continue
        m = LINK.match(line)
        if not m:
            continue
        title, url, desc = m.group(1), m.group(2), m.group(3).strip()
        gm = GH_REPO.match(url)
        if gm:
            key = gm.group(1).lower()
            if key in known_repo_keys or key in LIBRARY_REPOS or key.startswith("remotion-dev/template-"):
                continue
            known_repo_keys.add(key)
            try:
                r = gh(f"repos/{gm.group(1)}")
            except Exception:
                continue  # deleted or renamed repo
            if r["stargazers_count"] >= MIN_STARS and not r.get("fork"):
                item = repo_item(r, "awesome-remotion", fw="remotion")
                item["desc"] = item["desc"] or desc
                item["section"] = section
                repos.append(item)
        else:
            resources.append({
                "id": f"link:{url.rstrip('/').lower()}", "source": "awesome-remotion", "name": title, "kind": "resource",
                "framework": "remotion", "title": title, "desc": desc, "url": url, "section": section,
            })
    return repos, resources


STATIC_RESOURCES = [
    {
        "id": "link:https://lottiefiles.com/free-animations", "source": "lottiefiles", "name": "LottieFiles", "kind": "resource",
        "framework": "both", "title": "LottieFiles 免费动画",
        "desc": "上万个 Lottie 矢量动画，Remotion（@remotion/lottie）和 HyperFrames 都能嵌入。每个动画的授权以 LottieFiles 页面上写的为准。",
        "url": "https://lottiefiles.com/free-animations",
    },
]
