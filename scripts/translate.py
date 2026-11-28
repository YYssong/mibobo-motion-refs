"""Chinese descriptions via the mibobo API, cached by text hash so each text is paid for once."""
import hashlib
import json
import os
import re

from net import post_json

API = os.environ.get("MIBOBO_API_BASE", "https://mibobo.top/v1")
KEY = os.environ.get("MIBOBO_API_KEY", "")
MODEL = os.environ.get("MIBOBO_TRANSLATE_MODEL") or "gpt-6.2-sol"
MAX_PER_RUN = int(os.environ.get("MAX_TRANSLATE", "3000"))
BATCH = 25
CJK = re.compile(r"[一-鿿]")

SYSTEM = (
    "You translate short descriptions of video-animation code (Remotion / HyperFrames components, templates, repos) "
    "into concise Simplified Chinese for Chinese video creators. Keep product names, component names, code identifiers "
    "and commands unchanged. Do not add information. Reply with JSON only: {\"zh\": [..]} with exactly one string per input, same order."
)


def key_of(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _batch(texts):
    body = {
        "model": MODEL,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": json.dumps({"en": texts}, ensure_ascii=False)},
        ],
    }
    res = post_json(f"{API}/chat/completions", body, {"Authorization": f"Bearer {KEY}"})
    content = res["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", content, re.S)
    zh = json.loads(m.group(0))["zh"] if m else []
    if len(zh) != len(texts) or not all(isinstance(z, str) and z.strip() for z in zh):
        raise ValueError("translation reply did not match the input count")
    return zh


def apply(items, cache):
    """Fill item['zh'] from cache, translating missing texts when a key is set. Returns (translated, pending)."""
    todo = []
    for it in items:
        text = it.get("desc") or ""
        if not text:
            continue
        if CJK.search(text):
            continue  # already Chinese
        k = key_of(text)
        if k in cache:
            it["zh"] = cache[k]
        else:
            todo.append(it)
    if not KEY:
        return 0, len(todo)
    done = 0
    uniq = list({key_of(it["desc"]): it["desc"] for it in todo}.items())[:MAX_PER_RUN]
    for i in range(0, len(uniq), BATCH):
        chunk = uniq[i:i + BATCH]
        try:
            zh = _batch([t for _, t in chunk])
        except Exception as e:  # one bad batch must not stop the catalog update
            print(f"translate batch {i // BATCH} failed: {e}")
            continue
        for (k, _), z in zip(chunk, zh):
            cache[k] = z.strip()
            done += 1
    for it in todo:
        k = key_of(it["desc"])
        if k in cache:
            it["zh"] = cache[k]
    return done, len(todo) - sum(1 for it in todo if "zh" in it)
