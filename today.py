"""Update GitHub profile SVG stats (stdlib only, works with GITHUB_TOKEN or ACCESS_TOKEN)."""

import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET

USER = os.environ.get("USER_NAME") or "jovankasd"
TOKEN = os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
# Include linked/secondary commit author login used in Jovanka's own repos
AUTHOR_LOGINS = {USER.lower(), "jovankasuryadilla130705-tech"}
SVG_FILES = ("dark_mode.svg", "light_mode.svg")


def api_get(url):
    headers = {
        "User-Agent": f"{USER}-profile-updater",
        "Accept": "application/vnd.github+json",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as resp:
        raw = resp.read().decode("utf-8")
        return resp.status, (json.loads(raw) if raw.strip() else None), dict(resp.info())


def fetch_profile_stats():
    _, user, _ = api_get(f"https://api.github.com/users/{USER}")
    repos = []
    page = 1
    while True:
        _, batch, _ = api_get(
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
    loc_add = 0
    loc_del = 0
    loc_incomplete = False

    for repo in repos:
        if repo.get("fork"):
            continue
        name = repo["name"]
        try:
            _, data, hdrs = api_get(f"https://api.github.com/repos/{USER}/{name}/commits?per_page=1")
            link = hdrs.get("Link") or hdrs.get("link") or ""
            count = len(data or [])
            m = re.search(r'page=(\d+)>;\s*rel="last"', link)
            if m:
                count = int(m.group(1))
            commits += count
        except Exception:
            pass

        repo_loc_ok = False
        for _ in range(4):
            try:
                status, stats_data, _ = api_get(
                    f"https://api.github.com/repos/{USER}/{name}/stats/contributors"
                )
                if status == 202 or stats_data is None:
                    time.sleep(2.0)
                    continue
                if isinstance(stats_data, list):
                    for entry in stats_data:
                        login = ((entry.get("author") or {}).get("login") or "").lower()
                        if login in AUTHOR_LOGINS:
                            for wk in entry.get("weeks", []):
                                loc_add += wk.get("a", 0)
                                loc_del += wk.get("d", 0)
                repo_loc_ok = True
                break
            except Exception:
                break
        if not repo_loc_ok:
            loc_incomplete = True

    return {
        "repos": user["public_repos"],
        "contrib": len(repos),
        "stars": stars,
        "commits": commits,
        "followers": user["followers"],
        "loc_add": loc_add,
        "loc_del": loc_del,
        "loc_net": loc_add - loc_del,
        "loc_incomplete": loc_incomplete,
    }


def make_dots(seg_w, fixed_len):
    return "." * max(1, seg_w - fixed_len - 1) + " "


def update_svg(path, stats):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    repo_s = f"{stats['repos']:,}"
    contrib_s = f"{stats['contrib']:,}"
    star_s = f"{stats['stars']:,}"
    commit_s = f"{stats['commits']:,}"
    fol_s = f"{stats['followers']:,}"

    updates = {
        "repo_data": repo_s,
        "contrib_data": contrib_s,
        "repo_data_dots": make_dots(38, 9 + len(repo_s) + 15 + len(contrib_s) + 1),
        "star_data": star_s,
        "star_data_dots": make_dots(23, 7 + len(star_s)),
        "commit_data": commit_s,
        "commit_data_dots": make_dots(38, 11 + len(commit_s)),
        "follower_data": fol_s,
        "follower_data_dots": make_dots(23, 11 + len(fol_s)),
    }

    # Only overwrite LoC when GitHub returned complete stats (avoids cold-cache 202 dipping to 0)
    if not stats.get("loc_incomplete") and stats["loc_add"] > 0:
        net_s = f"{stats['loc_net']:,}"
        add_s = f"{stats['loc_add']:,}"
        del_s = f"{stats['loc_del']:,}"
        updates.update(
            {
                "loc_data": net_s,
                "loc_add": add_s,
                "loc_del": del_s,
                "loc_data_dots": make_dots(64, 27 + len(net_s) + 3 + len(add_s) + 5 + len(del_s) + 4),
            }
        )

    for elem_id, val in updates.items():
        escaped = val.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        pattern = rf'(id="{re.escape(elem_id)}"[^>]*>)[^<]*(</tspan>)'
        text, n = re.subn(pattern, rf"\g<1>{escaped}\g<2>", text, count=1)
        if n != 1:
            raise RuntimeError(f"Expected id='{elem_id}' once in {path}, matched {n}")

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
