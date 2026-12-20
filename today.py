"""Update GitHub profile SVG stats (stdlib only, works with GITHUB_TOKEN or ACCESS_TOKEN)."""

from datetime import datetime
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET

USER = os.environ.get("USER_NAME") or "jovankasd"
TOKEN = os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
RULE_W = 64
SVG_FILES = ("dark_mode.svg", "light_mode.svg")
SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)


def api_get(url):
    headers = {
        "User-Agent": f"{USER}-profile-updater",
        "Accept": "application/vnd.github+json",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8")), dict(resp.info())


def fetch_profile_stats():
    user, _ = api_get(f"https://api.github.com/users/{USER}")
    repos = []
    page = 1
    while True:
        batch, _ = api_get(
            f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner&page={page}"
        )
        if not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    stars = sum(r.get("stargazers_count", 0) for r in repos)
    commits = 0
    lang_bytes = {}
    for repo in repos:
        if repo.get("fork"):
            continue
        name = repo["name"]
        try:
            data, hdrs = api_get(f"https://api.github.com/repos/{USER}/{name}/commits?per_page=1")
            link = hdrs.get("Link") or hdrs.get("link") or ""
            count = len(data)
            m = re.search(r'page=(\d+)>;\s*rel="last"', link)
            if m:
                count = int(m.group(1))
            commits += count
        except Exception:
            pass
        try:
            langs, _ = api_get(f"https://api.github.com/repos/{USER}/{name}/languages")
            for lang, size in langs.items():
                lang_bytes[lang] = lang_bytes.get(lang, 0) + size
        except Exception:
            pass

    sorted_langs = sorted(lang_bytes.items(), key=lambda x: -x[1])
    skip = {"Jupyter Notebook", "Standard ML", "Shell", "PLpgSQL"}
    picked = [k for k, _ in sorted_langs if k not in skip][:5]
    if not picked:
        picked = [k for k, _ in sorted_langs[:5]]

    created = datetime.strptime(user["created_at"][:10], "%Y-%m-%d").strftime("%b %Y")
    return {
        "repos": f"{user['public_repos']:,}",
        "stars": f"{stars:,}",
        "followers": f"{user['followers']:,}",
        "commits": f"{commits:,}",
        "since": created,
        "langs": ", ".join(picked),
    }


def make_dots(seg_w, prefix_len, value):
    return "." * max(2, seg_w - prefix_len - len(value) - 1) + " "


def update_svg(path, stats):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    updates = {
        "repo_data": stats["repos"],
        "repo_data_dots": make_dots(18, 9, stats["repos"]),
        "star_data": stats["stars"],
        "star_data_dots": make_dots(19, 10, stats["stars"]),
        "follower_data": stats["followers"],
        "follower_data_dots": make_dots(27, 14, stats["followers"]),
        "commit_data": stats["commits"],
        "commit_data_dots": make_dots(26, 11, stats["commits"]),
        "since_data": stats["since"],
        "since_data_dots": make_dots(38, 17, stats["since"]),
        "langs_data": stats["langs"],
        "langs_data_dots": make_dots(RULE_W, 13, stats["langs"]),
    }

    for elem_id, val in updates.items():
        escaped = val.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        pattern = rf'(id="{re.escape(elem_id)}"[^>]*>)[^<]*(</tspan>)'
        text, n = re.subn(pattern, rf"\g<1>{escaped}\g<2>", text, count=1)
        if n != 1:
            raise RuntimeError(f"Expected element id='{elem_id}' once in {path}, matched {n}")

    ET.fromstring(text.encode("utf-8"))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    stats = fetch_profile_stats()
    print("Fetched stats:", json.dumps(stats))
    for svg_file in SVG_FILES:
        if os.path.exists(svg_file):
            update_svg(svg_file, stats)
            print(f"Updated {svg_file}")
