"""Item-level sources: registries that list individual blocks / components / templates."""
from concurrent.futures import ThreadPoolExecutor

from net import get_json, gh, raw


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
