from __future__ import annotations

import concurrent.futures
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_oprize_22_26"
OUT_DIR.mkdir(parents=True, exist_ok=True)

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/json,*/*",
}


def http_get(url: str, timeout: float = 20.0) -> bytes:
    req = urllib.request.Request(url, headers=UA, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def http_head_len(url: str, timeout: float = 12.0) -> tuple[int, int]:
    req = urllib.request.Request(url, headers=UA, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            cl = int(r.headers.get("Content-Length") or 0)
            return r.status, cl
    except Exception:
        return 0, 0


def list_gh_tree(owner: str, repo: str, subpath: str = "", branch: str = "main") -> list[dict]:
    url = (
        f"https://github.com/{owner}/{repo}"
        if not subpath
        else f"https://github.com/{owner}/{repo}/tree/{branch}/"
        + "/".join(urllib.parse.quote(s) for s in subpath.split("/"))
    )
    html = http_get(url, 20.0).decode("utf-8", errors="ignore")
    for m in re.finditer(
        r'<script type="application/json" data-target="react-app\.embeddedData">(.*?)</script>',
        html,
        re.DOTALL,
    ):
        try:
            data = json.loads(m.group(1))
            items = ((data.get("payload") or {}).get("tree") or {}).get("items") or []
            if items:
                return items
        except Exception:
            pass
    return []


def main() -> None:
    # 1. Load existing 154 PDFs from Jackksonns + check 2023/F and 2026/*
    idx_path = ROOT_DIR / "pipeline" / ".cache" / "mcm_2022_2026" / "mcm_html_index.json"
    existing_idx = json.loads(idx_path.read_text(encoding="utf-8"))
    jack_files: set[str] = set()
    for entry in existing_idx:
        if entry["repo"] == "Jackksonns/MCM-ICM-Outstanding-Papers":
            jack_files.update(entry["files"])

    # Check root of Jackksonns for 2026 and check 2023/F
    root_items = list_gh_tree("Jackksonns", "MCM-ICM-Outstanding-Papers")
    root_names = [x.get("name", "") for x in root_items]
    print("Jackksonns root:", root_names)

    extra_dirs = ["2023/F"]
    if "2026" in root_names:
        for p in ("A", "B", "C", "D", "E", "F"):
            extra_dirs.append(f"2026/{p}")

    for sub in extra_dirs:
        try:
            items = list_gh_tree("Jackksonns", "MCM-ICM-Outstanding-Papers", sub, "main")
            for it in items:
                p = it.get("path", "")
                if p.lower().endswith(".pdf"):
                    jack_files.add(p)
            print(f"Jackksonns {sub}: {len(items)} items")
        except Exception as e:
            print(f"Jackksonns {sub} err: {e}")

    # 2. Check GitHub Search API for 2026 MCM/ICM Outstanding / O-Prize repositories
    gh_2026_repos: list[dict] = []
    queries = [
        "2026 MCM Outstanding",
        "2026 ICM Outstanding",
        "2026 MCM O prize",
        "2026 美赛 O奖",
        "MCM 2026 Outstanding Winner",
        "2025 MCM Outstanding Winner",
        "2024 MCM Outstanding Winner",
        "2023 MCM Outstanding Winner",
    ]
    seen_repos: set[str] = set()
    for q in queries:
        api_u = f"https://api.github.com/search/repositories?q={urllib.parse.quote(q)}&per_page=20"
        try:
            raw = json.loads(http_get(api_u, 15.0).decode("utf-8", errors="ignore"))
            for it in raw.get("items", []):
                fn = it.get("full_name", "")
                if fn and fn not in seen_repos:
                    seen_repos.add(fn)
                    gh_2026_repos.append({
                        "full_name": fn,
                        "description": it.get("description") or "",
                        "default_branch": it.get("default_branch") or "main",
                        "stars": it.get("stargazers_count", 0),
                    })
        except Exception as e:
            print(f"GH search '{q}' err: {e}")
    print(f"Found {len(gh_2026_repos)} candidate repos via GitHub Search API")
    for r in gh_2026_repos[:25]:
        print("  REPO:", r["full_name"], "|", r["description"][:80])

    # 3. Check 2026 candidate repos + GuangLun2000/COMAP-MCM-2026 + cherydeng/MCM-ICM + Kirito-Elucidator/MathModel-QA-Engine + zichuanJI/2026MCM_stats
    extra_check_repos = [
        ("GuangLun2000", "COMAP-MCM-2026", "main"),
        ("cherydeng", "MCM-ICM", "main"),
        ("Kirito-Elucidator", "MathModel-QA-Engine", "main"),
        ("zichuanJI", "2026MCM_stats", "main"),
        ("dick20", "MCM-ICM", "master"),
    ]
    for r in gh_2026_repos:
        if any(k in (r["full_name"] + " " + r["description"]).lower() for k in ("2026", "26", "outstanding", "o奖", "o-prize", "o_prize", "informs", "siam")):
            o, n = r["full_name"].split("/", 1)
            extra_check_repos.append((o, n, r["default_branch"]))

    repo_trees: dict[str, list[str]] = {}
    seen_chk: set[str] = set()
    for owner, repo, br in extra_check_repos:
        key = f"{owner}/{repo}"
        if key in seen_chk:
            continue
        seen_chk.add(key)
        try:
            items = list_gh_tree(owner, repo, "", br)
            paths = []
            for it in items:
                p = it.get("path", "")
                ct = it.get("contentType", "")
                paths.append(f"{ct}:{p}")
                if ct == "directory" and any(k in p.lower() for k in ("2026", "2025", "2024", "2023", "2022", "paper", "pdf", "data", "fig", "o", "result")):
                    sub_it = list_gh_tree(owner, repo, p, br)
                    for sit in sub_it[:40]:
                        paths.append(f"  {sit.get('contentType','')}:{sit.get('path','')}")
            repo_trees[key] = paths
            print(f"TREE {key}: {paths[:12]}")
        except Exception as e:
            print(f"TREE {key} err: {e}")

    # 4. Also check SourceForge mcm-icm files page for 2026 / 2025 / 2024 / 2023
    sf_info = {}
    for sf_sub in ("", "2026/", "2025/", "2024/"):
        try:
            sf_html = http_get(f"https://sourceforge.net/projects/mcm-icm/files/{sf_sub}", 15.0).decode("utf-8", errors="ignore")
            names = sorted(set(re.findall(r'title="([^"]+(?:\.pdf|/))" class="folder|file', sf_html)))
            links = sorted(set(re.findall(r'/projects/mcm-icm/files/([^"\']+)', sf_html)))
            sf_info[sf_sub or "root"] = links[:35]
            print(f"SF {sf_sub or 'root'}: {links[:12]}")
        except Exception as e:
            print(f"SF {sf_sub} err: {e}")

    # 5. Probe Content-Length on all Jackksonns PDFs in parallel (fast HEAD)
    sorted_jack = sorted(jack_files)
    print(f"Probing HEAD Content-Length for {len(sorted_jack)} Jackksonns O-Prize PDFs...")

    def _probe_one(rel: str) -> dict:
        u = f"https://raw.githubusercontent.com/Jackksonns/MCM-ICM-Outstanding-Papers/main/{rel}"
        st, cl = http_head_len(u)
        parts = rel.split("/")
        yr = int(parts[0])
        prob = parts[1]
        team = Path(parts[2]).stem
        return {"year": yr, "prob": prob, "team": team, "path": rel, "url": u, "status": st, "bytes": cl}

    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as ex:
        jack_meta = list(ex.map(_probe_one, sorted_jack))

    by_yr: dict[int, list[dict]] = {}
    for m in jack_meta:
        by_yr.setdefault(m["year"], []).append(m)
    for yr, arr in sorted(by_yr.items()):
        under_10m = [x for x in arr if 50_000 < x["bytes"] < 10_500_000]
        print(f"Year {yr}: total={len(arr)}, native/compact (<10.5MB)={len(under_10m)}")

    out = {
        "jackksonns_pdfs": jack_meta,
        "gh_search_repos": gh_2026_repos,
        "repo_trees": repo_trees,
        "sourceforge": sf_info,
    }
    (OUT_DIR / "discovery_index.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Saved discovery_index.json")


if __name__ == "__main__":
    main()
