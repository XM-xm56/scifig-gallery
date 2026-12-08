import concurrent.futures
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
WORK_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_oprize_22_26"
PDF_CACHE = WORK_DIR / "pdfs"
RAW_2026_DIR = WORK_DIR / "raw_2026"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"


def curl_bytes(url: str, max_time: int = 75) -> bytes:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as tf:
        tmp_p = Path(tf.name)
    try:
        cmd = [
            "curl.exe",
            "-sSL",
            "--http1.1",
            "--retry",
            "2",
            "--retry-delay",
            "1",
            "--connect-timeout",
            "12",
            "--max-time",
            str(max_time),
            "-A",
            UA,
            "-o",
            str(tmp_p),
            url,
        ]
        proc = subprocess.run(cmd, capture_output=True)
        if proc.returncode != 0 or not tmp_p.is_file():
            raise RuntimeError(f"curl exit {proc.returncode}")
        return tmp_p.read_bytes()
    finally:
        tmp_p.unlink(missing_ok=True)


def curl_to_file(url: str, dst: Path, max_time: int = 85) -> bool:
    tmp = dst.with_suffix(".part")
    try:
        cmd = [
            "curl.exe",
            "-sSL",
            "--http1.1",
            "--retry",
            "2",
            "--retry-delay",
            "1",
            "--connect-timeout",
            "12",
            "--max-time",
            str(max_time),
            "-A",
            UA,
            "-o",
            str(tmp),
            url,
        ]
        proc = subprocess.run(cmd, capture_output=True)
        if proc.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 40_000:
            head = tmp.open("rb").read(8)
            if dst.suffix.lower() == ".pdf" and not head.startswith(b"%PDF"):
                tmp.unlink(missing_ok=True)
                return False
            tmp.replace(dst)
            return True
    except Exception:
        pass
    tmp.unlink(missing_ok=True)
    return False


def find_existing_pdf(team: str) -> str | None:
    for d in (
        PDF_CACHE,
        ROOT_DIR / "pipeline" / ".cache" / "mcm_raw_downloads",
        ROOT_DIR / "pipeline" / ".cache" / "mega_batch" / "mcm_pdfs",
        ROOT_DIR / "pipeline" / ".cache" / "wave2_batch" / "mcm_2024",
    ):
        if d.is_dir():
            for f in d.glob(f"*{team}*.pdf"):
                if f.stat().st_size > 50_000:
                    return str(f)
    return None


def discover_2026_items() -> tuple[list[dict], list[dict]]:
    RAW_2026_DIR.mkdir(parents=True, exist_ok=True)
    pdf_specs: list[dict] = []
    direct_imgs: list[dict] = []

    oprize_2026_teams: dict[str, str] = {
        "2608346": "A", "2612473": "A", "2616026": "A", "2618526": "A",
        "2602524": "B", "2621057": "B", "2612354": "C",
    }

    # 1. Fetch official 2026 COMAP results PDFs and extract any ASCII 26xxxxx numbers
    try:
        res_html = curl_bytes("https://www.contest.comap.com/2026/results.html", 25).decode("utf-8", errors="ignore")
        pdf_links = re.findall(r'href="([^"]+2026[^"]*Results[^"]*\.pdf)"', res_html, re.IGNORECASE)
        res_dir = WORK_DIR / "comap_2026_results"
        res_dir.mkdir(parents=True, exist_ok=True)
        for rel in pdf_links[:6]:
            full_u = urllib.parse.urljoin("https://www.contest.comap.com/2026/results.html", rel)
            fn = os.path.basename(urllib.parse.urlparse(full_u).path)
            dst = res_dir / fn
            if not dst.is_file():
                curl_to_file(full_u, dst, 30)
        print(f"[2026 COMAP] Downloaded {len(pdf_links[:6])} official 2026 results PDFs", flush=True)
    except Exception as e:
        print(f"[2026 COMAP WARN] {e}", flush=True)

    # 2. Search GitHub repositories for 2026 MCM/ICM O-Prize / Outstanding / high-award repos
    queries = [
        "2026 MCM Outstanding",
        "2026 ICM Outstanding",
        "2026 MCM O prize",
        "2026 美赛 O奖",
        "2608346 OR 2612473 OR 2616026 OR 2618526 OR 2602524 OR 2621057 OR 2612354",
    ]
    candidate_repos: list[dict] = []
    seen_r: set[str] = set()
    for qi, q in enumerate(queries):
        if qi > 0:
            time.sleep(6.2)
        try:
            api_u = f"https://api.github.com/search/repositories?q={urllib.parse.quote(q)}&per_page=20"
            raw = json.loads(curl_bytes(api_u, 20).decode("utf-8", errors="ignore"))
            for it in raw.get("items", []):
                fn = it.get("full_name", "")
                if fn and fn not in seen_r:
                    seen_r.add(fn)
                    candidate_repos.append({
                        "full_name": fn,
                        "desc": it.get("description") or "",
                        "branch": it.get("default_branch") or "main",
                        "stars": it.get("stargazers_count", 0),
                    })
        except Exception as e:
            print(f"[2026 GH SEARCH] '{q[:30]}': {e}", flush=True)

    print(f"[2026 GH] Found {len(candidate_repos)} candidate 2026 repos:", flush=True)
    for r in candidate_repos:
        print(f"  - {r['full_name']} ({r['stars']}*): {r['desc'][:85]}", flush=True)

    for r in candidate_repos[:20]:
        fn = r["full_name"]
        br = r["branch"]
        low_meta = (fn + " " + r["desc"]).lower()
        if any(bad in low_meta for bad in ("honorable", "h奖", "h-prize", "meritorious", "m奖", "s奖", "successful participant")):
            continue
        is_explicit_o = any(
            ok in low_meta
            for ok in (
                "outstanding", "o_prize", "o-prize", "o奖", "o_award", "o award",
                "siam", "informs", "ben fusaro",
                "2608346", "2612473", "2616026", "2618526", "2602524", "2621057", "2612354",
            )
        )
        if not is_explicit_o:
            continue

        try:
            tree_u = f"https://api.github.com/repos/{fn}/git/trees/{br}?recursive=1"
            tdata = json.loads(curl_bytes(tree_u, 20).decode("utf-8", errors="ignore"))
            for node in tdata.get("tree", []):
                p = node.get("path", "")
                sz = node.get("size") or 0
                lp = p.lower()
                if any(skip in lp for skip in ("problem_", "contest_ai_policy", "subprocess", "翻译")):
                    continue
                enc_p = "/".join(urllib.parse.quote(s) for s in p.split("/"))
                raw_u = f"https://raw.githubusercontent.com/{fn}/{br}/{enc_p}"
                blob_u = f"https://github.com/{fn}/blob/{br}/{enc_p}"
                m_t = re.search(r"(26\d{5})", fn + "/" + p + " " + r["desc"])
                team_id = m_t.group(1) if m_t else re.sub(r"[^a-zA-Z0-9]", "", fn)[-7:]
                m_pr = re.search(r"[_/\-\s]([A-F])[_/\-\s]", " " + fn + " " + p + " " + r["desc"] + " ", re.IGNORECASE)
                prob = oprize_2026_teams.get(team_id) or (m_pr.group(1).upper() if m_pr else "C")

                if lp.endswith(".pdf") and 80_000 < sz < 42_000_000:
                    dst = PDF_CACHE / f"mcm_2026_{prob}_{team_id}.pdf"
                    if dst.is_file() or curl_to_file(raw_u, dst, 80):
                        pdf_specs.append({
                            "year": 2026,
                            "prob": prob,
                            "team": team_id,
                            "local_pdf": str(dst),
                            "paper_url": blob_u,
                            "github_url": f"https://github.com/{fn}",
                        })
                        print(f"[2026 O-PRIZE PDF] {fn}/{p} -> {dst.name}", flush=True)
                elif lp.endswith((".png", ".jpg", ".jpeg")) and 40_000 < sz < 8_000_000:
                    safe_n = re.sub(r"[^a-zA-Z0-9_.-]+", "_", f"2026_{prob}_{team_id}_{os.path.basename(p)}")
                    dst_i = RAW_2026_DIR / safe_n
                    if dst_i.is_file() or curl_to_file(raw_u, dst_i, 40):
                        direct_imgs.append({
                            "year": 2026,
                            "prob": prob,
                            "team": team_id,
                            "repo": fn,
                            "desc": r["desc"],
                            "image_path": str(dst_i),
                            "paper_url": f"https://github.com/{fn}",
                            "github_url": f"https://github.com/{fn}",
                        })
        except Exception as e:
            print(f"[2026 TREE WARN] {fn}: {e}", flush=True)

    return pdf_specs, direct_imgs


def main() -> None:
    PDF_CACHE.mkdir(parents=True, exist_ok=True)

    # 1. Discover 2026 O-Prize items first via curl.exe
    pdfs_2026, imgs_2026 = discover_2026_items()

    # 2. Build balanced round-robin download queue across all (year, problem) buckets in 2022..2025
    disc = json.loads((WORK_DIR / "discovery_index.json").read_text(encoding="utf-8"))
    jack_pdfs = disc.get("jackksonns_pdfs", [])

    already_imported = {"2504223", "2500759", "2203120", "2300348", "2508861"}
    ready: list[dict] = list(pdfs_2026)
    buckets: dict[tuple[int, str], list[dict]] = {}

    for m in jack_pdfs:
        team = m["team"]
        if team in already_imported or m.get("bytes", 0) <= 50_000:
            continue
        spec = {
            "year": m["year"],
            "prob": m["prob"],
            "team": team,
            "bytes": m["bytes"],
            "url": m["url"],
            "paper_url": f"https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/{m['path']}",
            "github_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers",
        }
        loc = find_existing_pdf(team)
        if loc:
            spec["local_pdf"] = loc
            ready.append(spec)
        else:
            buckets.setdefault((m["year"], m["prob"]), []).append(spec)

    # Sort each bucket smallest-first, then interleave up to 4 per (year, problem) across 2025, 2024, 2023, 2022
    for k in buckets:
        buckets[k].sort(key=lambda x: x["bytes"])

    to_fetch: list[dict] = []
    for round_i in range(4):
        for yr in (2025, 2024, 2023, 2022):
            for pr in ("A", "B", "C", "D", "E", "F"):
                arr = buckets.get((yr, pr), [])
                if round_i < len(arr):
                    to_fetch.append(arr[round_i])

    print(
        f"Already cached locally: {len(ready)} PDFs; Balanced queue to download via curl.exe: {len(to_fetch)} PDFs.",
        flush=True,
    )

    def _dl(sp: dict) -> dict | None:
        dst = PDF_CACHE / f"mcm_{sp['year']}_{sp['prob']}_{sp['team']}.pdf"
        if curl_to_file(sp["url"], dst, max_time=95):
            out = dict(sp)
            out["local_pdf"] = str(dst)
            return out
        print(f"[DL SKIP] {sp['year']}-{sp['prob']} #{sp['team']}", flush=True)
        return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(_dl, sp) for sp in to_fetch]
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            done += 1
            res = fut.result()
            if res:
                ready.append(res)
            if done % 10 == 0 or done == len(to_fetch):
                print(f"[CURL DL] {done}/{len(to_fetch)} finished (total ready={len(ready)})", flush=True)

    manifest = {
        "ready_pdfs": ready,
        "direct_2026_images": imgs_2026,
    }
    (WORK_DIR / "downloaded_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    by_yr = {}
    for x in ready:
        by_yr[x["year"]] = by_yr.get(x["year"], 0) + 1
    print(f"ALL DOWNLOADS COMPLETE! Ready PDFs by year: {by_yr}, 2026 direct imgs: {len(imgs_2026)}", flush=True)


if __name__ == "__main__":
    main()
