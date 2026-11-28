"""HTTP helpers: GitHub API with token, raw file fetch, retries. Standard library only."""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "mibobo-motion-refs/1.0"
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")


def _request(url, headers=None, data=None, timeout=60):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            # 404 is an answer, not a transient failure.
            if e.code == 404:
                raise
            last = e
            # Search API secondary rate limit: back off longer.
            wait = 30 if e.code in (403, 429) else 3 * (attempt + 1)
            print(f"retry {attempt + 1} after HTTP {e.code}: {url}", file=sys.stderr, flush=True)
        except (urllib.error.URLError, TimeoutError) as e:
            last = e
            wait = 3 * (attempt + 1)
            print(f"retry {attempt + 1} after {e}: {url}", file=sys.stderr, flush=True)
        time.sleep(wait)
    raise RuntimeError(f"GET {url} failed: {last}")


def get_json(url):
    return json.loads(_request(url))


def gh(path, **params):
    """GitHub REST API GET, e.g. gh('search/repositories', q='topic:remotion')."""
    qs = urllib.parse.urlencode(params)
    url = f"https://api.github.com/{path}" + (f"?{qs}" if qs else "")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return json.loads(_request(url, headers))


def raw(repo, branch, path):
    return get_json(f"https://raw.githubusercontent.com/{repo}/{branch}/{path}")


def raw_text(repo, branch, path):
    return _request(f"https://raw.githubusercontent.com/{repo}/{branch}/{path}").decode("utf-8")


def post_json(url, body, headers, timeout=180):
    data = json.dumps(body).encode("utf-8")
    return json.loads(_request(url, {"Content-Type": "application/json", **headers}, data, timeout))

