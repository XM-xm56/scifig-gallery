from __future__ import annotations

import concurrent.futures
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # type: ignore[no-redef]

from figpipe.ingestors.pdf_ingestor import _extract_page_candidates_pymupdf

WORK_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_oprize_22_26"
PDF_CACHE = WORK_DIR / "pdfs"
CROP_DIR = WORK_DIR / "candidates"
SHEET_DIR = WORK_DIR / "sheets"

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
}

POS_CAP_RE = re.compile(
    r"(our\s+work|flow\s*chart|workflow|framework|overview|roadmap|architecture|overall\s+structure|model\s+structure|research\s+framework|technical\s+route|thinking\s+process|mind\s*map|process\s+of\s+our|modeling\s+process|system\s+diagram|study\s+framework)",
    re.IGNORECASE,
)
NEG_CAP_RE = re.compile(
    r"(scatter|histogram|heatmap|correlation\s+matrix|confusion\s+matrix|sensitivity\s+analysis\s+of|time\s+series\s+of|curve\s+of|fitting\s+result|distribution\s+map|geographical|topographic|residual|roc\s+curve|elbow\s+method|scree\s+plot)",
    re.IGNORECASE,
)


def http_get(url: str, timeout: float = 55.0) -> bytes:
    req = urllib.request.Request(url, headers=UA, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def extract_paper_title(doc: fitz.Document, fallback: str) -> str:
    if len(doc) == 0:
        return fallback
    blocks = doc[0].get_text("dict").get("blocks", [])
    best_txt = ""
    best_sz = 0.0
    for b in blocks:
        for line in b.get("lines", []):
            txt = "".join(sp.get("text", "") for sp in line.get("spans", [])).strip()
            if len(txt) < 6:
                continue
            low = txt.lower()
            if (
                any(
                    k in low
                    for k in (
                        "summary",
                        "team control",
                        "problem chosen",
                        "mcm/icm",
                        "2022",
                        "2023",
                        "2024",
                        "2025",
                        "2026",
                    )
                )
                and len(txt) < 28
            ):
                continue
            sz = max((float(sp.get("size", 0)) for sp in line.get("spans", [])), default=0.0)
            if sz > best_sz + 0.6:
                best_sz = sz
                best_txt = txt
            elif abs(sz - best_sz) <= 0.6 and best_sz >= 11.5:
                best_txt = f"{best_txt} {txt}".strip()
    clean = " ".join(best_txt.split())
    return clean if len(clean) >= 8 else fallback


def score_flowchart_image(img_path: Path, caption: str, page_num: int) -> dict:
    """Computes objective flowchart & aesthetic metrics to reject plots/photos/plain B&W charts."""
    with Image.open(img_path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        if w < 520 or h < 220:
            return {"keep": False, "reason": "too_small", "score": -999}
        aspect = w / max(1.0, float(h))
        if aspect < 0.82 or aspect > 4.6:
            return {"keep": False, "reason": f"bad_aspect_{aspect:.2f}", "score": -999}

        sw = min(600, w)
        sh = max(60, int(round(h * (sw / w))))
        arr = np.asarray(rgb.resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.int16)

    dx = np.abs(arr[:, 2:, :] - arr[:, :-2, :]).max(axis=2)
    dy = np.abs(arr[2:, :, :] - arr[:-2, :, :]).max(axis=2)
    flat_mask = (dx[:-2, :] <= 3) & (dy[:, :-2] <= 3)
    flat_ratio = float(flat_mask.mean())

    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    chroma = mx - mn
    white_ratio = float(((mn >= 236) & (chroma <= 14)).mean())
    colored_ratio = float((chroma >= 18).mean())
    pastel_card_ratio = float(((mn >= 145) & (mx <= 252) & (chroma >= 14)).mean())

    if flat_ratio < 0.36 or white_ratio < 0.10:
        return {"keep": False, "reason": "photo_or_dense", "score": -500}

    if colored_ratio < 0.025:
        return {"keep": False, "reason": "monochrome", "score": -400}

    col_pts = arr[chroma >= 22]
    hue_bins = 0
    if len(col_pts) >= 50:
        cr = col_pts[:, 0].astype(np.float32)
        cg = col_pts[:, 1].astype(np.float32)
        cb = col_pts[:, 2].astype(np.float32)
        ang = np.arctan2(np.sqrt(3) * (cg - cb), 2 * cr - cg - cb)
        bins = np.floor(((ang + math.pi) / (2 * math.pi)) * 12).astype(int) % 12
        counts = np.bincount(bins, minlength=12)
        hue_bins = int((counts >= max(15, len(col_pts) * 0.04)).sum())

    score = 0.0
    score += flat_ratio * 35.0
    score += min(0.45, pastel_card_ratio) * 68.0
    score += min(0.40, colored_ratio) * 40.0
    score += min(6, hue_bins) * 5.8

    if POS_CAP_RE.search(caption):
        score += 55.0
    if NEG_CAP_RE.search(caption) and not POS_CAP_RE.search(caption):
        score -= 65.0
    if page_num in (2, 3, 4):
        score += 18.0
    elif page_num == 5:
        score += 8.0

    return {
        "keep": score >= 44.0,
        "score": round(score, 2),
        "w": w,
        "h": h,
        "flat_ratio": round(flat_ratio, 3),
        "white_ratio": round(white_ratio, 3),
        "colored_ratio": round(colored_ratio, 3),
        "pastel_ratio": round(pastel_card_ratio, 3),
        "hue_bins": hue_bins,
    }


def extract_scanned_page_diagram(page_img: Image.Image, out_path: Path) -> Path | None:
    """Finds a colorful flowchart band on a scanned full-page raster image (excluding top/bottom 6% margins)."""
    rgb = page_img.convert("RGB")
    W, H = rgb.size
    arr = np.asarray(rgb, dtype=np.int16)
    y_top = int(H * 0.06)
    y_bot = int(H * 0.94)
    sub = arr[y_top:y_bot, int(W * 0.055) : int(W * 0.945), :]
    mx = sub.max(axis=2)
    mn = sub.min(axis=2)
    chroma = mx - mn

    row_col = (chroma >= 20).mean(axis=1)
    row_ink = (mn < 235).mean(axis=1)
    smooth_col = np.convolve((row_col >= 0.025).astype(float), np.ones(25) / 25.0, mode="same")
    active = (row_col >= 0.03) | ((row_ink >= 0.04) & (smooth_col > 0.25))

    spans: list[tuple[int, int]] = []
    in_s = False
    s0 = 0
    for i, v in enumerate(active):
        if v and not in_s:
            s0 = i
            in_s = True
        elif not v and in_s:
            if i - s0 >= int(H * 0.15):
                spans.append((s0, i))
            in_s = False
    if in_s and len(active) - s0 >= int(H * 0.15):
        spans.append((s0, len(active)))

    merged: list[tuple[int, int]] = []
    for a, b in spans:
        if merged and a - merged[-1][1] < int(H * 0.024):
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))

    best = None
    best_col_mass = 0.0
    for a, b in merged:
        span_h = b - a
        if span_h < int(H * 0.16) or span_h > int(H * 0.72):
            continue
        band = sub[a:b, :, :]
        cm = float(((band.max(axis=2) - band.min(axis=2)) >= 22).mean())
        if cm >= 0.055 and cm * span_h > best_col_mass:
            best_col_mass = cm * span_h
            best = (a + y_top, b + y_top)

    if not best:
        return None

    ya, yb = best
    band_full = arr[ya:yb, :, :]
    col_nonwhite = (band_full.min(axis=2) < 242).mean(axis=0)
    xs = np.where(col_nonwhite > 0.015)[0]
    if len(xs) < 10:
        return None
    xa = max(int(W * 0.045), int(xs[0]) - 12)
    xb = min(int(W * 0.955), int(xs[-1]) + 12)
    if (xb - xa) < int(W * 0.48):
        return None

    crop = rgb.crop((xa, max(y_top, ya - 10), xb, min(y_bot, yb + 10)))
    crop.save(out_path)
    return out_path


def find_local_cached_pdf(team: str) -> Path | None:
    for d in (
        PDF_CACHE,
        ROOT_DIR / "pipeline" / ".cache" / "mcm_raw_downloads",
        ROOT_DIR / "pipeline" / ".cache" / "mega_batch" / "mcm_pdfs",
        ROOT_DIR / "pipeline" / ".cache" / "wave2_batch" / "mcm_2024",
    ):
        if d.is_dir():
            for f in d.glob(f"*{team}*.pdf"):
                if f.stat().st_size > 50_000:
                    return f
    return None


def discover_2026_oprize_repos() -> list[dict]:
    """Fetches official 2026 COMAP O-Prize team control numbers and searches GitHub for open-sourced 2026 O-Prize PDFs."""
    found_2026: list[dict] = []
    oprize_2026_teams: dict[str, str] = {}

    # 1. Fetch official 2026 results HTML & PDFs from COMAP
    try:
        res_html = http_get("https://www.contest.comap.com/2026/results.html", 20.0).decode("utf-8", errors="ignore")
        pdf_links = re.findall(r'href="([^"]+2026[^"]*Results[^"]*\.pdf)"', res_html, re.IGNORECASE)
        print(f"[2026 COMAP] Found {len(pdf_links)} official results PDFs: {pdf_links[:6]}")
        for rel in pdf_links[:6]:
            full_u = urllib.parse.urljoin("https://www.contest.comap.com/2026/results.html", rel)
            m_prob = re.search(r"Problem[_-]?([A-F])", full_u, re.IGNORECASE)
            prob = m_prob.group(1).upper() if m_prob else "C"
            try:
                pbytes = http_get(full_u, 25.0)
                doc = fitz.open(stream=pbytes, filetype="pdf")
                # Page 1-2 of COMAP Results PDF lists Outstanding Winners before Finalist Winners
                full_txt = ""
                for pi in range(min(3, len(doc))):
                    full_txt += "\n" + doc[pi].get_text("text")
                doc.close()
                if "Finalist" in full_txt:
                    out_sec = full_txt.split("Finalist")[0]
                else:
                    out_sec = full_txt[:3500]
                for tnum in re.findall(r"\b(26\d{5})\b", out_sec):
                    oprize_2026_teams[tnum] = prob
            except Exception as e:
                print(f"[2026 COMAP PDF WARN] {full_u}: {e}")
    except Exception as e:
        print(f"[2026 COMAP HTML WARN] {e}")

    # Seed known 2026 Special/O-Prize control numbers from COMAP 2026 press release
    for tnum, pr in [
        ("2608346", "A"), ("2612473", "A"), ("2616026", "A"), ("2618526", "A"),
        ("2602524", "B"), ("2621057", "B"), ("2612354", "C"),
    ]:
        oprize_2026_teams.setdefault(tnum, pr)

    print(f"[2026 COMAP] Total verified 2026 O-Prize team numbers: {len(oprize_2026_teams)} -> {list(oprize_2026_teams.items())[:15]}")

    # 2. Query GitHub Search API in polite batches (8 requests max, 6.5s spacing to respect 10 req/min unauth limit)
    tlist = sorted(oprize_2026_teams.keys())
    search_queries: list[str] = [
        '"Outstanding" "2026" MCM',
        '"O-Prize" OR "O奖" 2026 MCM',
    ]
    for i in range(0, min(len(tlist), 36), 6):
        chunk = tlist[i : i + 6]
        search_queries.append(" OR ".join(chunk))

    candidate_repos: list[dict] = []
    seen_r: set[str] = set()
    for qi, q in enumerate(search_queries[:8]):
        if qi > 0:
            time.sleep(6.5)
        try:
            api_u = f"https://api.github.com/search/repositories?q={urllib.parse.quote(q)}&per_page=15"
            raw = json.loads(http_get(api_u, 15.0).decode("utf-8", errors="ignore"))
            for it in raw.get("items", []):
                fn = it.get("full_name", "")
                if fn and fn not in seen_r:
                    seen_r.add(fn)
                    candidate_repos.append({
                        "full_name": fn,
                        "desc": it.get("description") or "",
                        "branch": it.get("default_branch") or "main",
                    })
        except Exception as e:
            print(f"[2026 GH SEARCH] '{q[:32]}': {e}")

    print(f"[2026 GH] Candidate repos discovered: {[r['full_name'] for r in candidate_repos]}")

    # Check git tree via GitHub Git Trees API (1 call per repo; core API allows 60 req/hr!)
    for r in candidate_repos[:15]:
        fn = r["full_name"]
        br = r["branch"]
        try:
            tree_u = f"https://api.github.com/repos/{fn}/git/trees/{br}?recursive=1"
            tdata = json.loads(http_get(tree_u, 15.0).decode("utf-8", errors="ignore"))
            for node in tdata.get("tree", []):
                p = node.get("path", "")
                sz = node.get("size", 0)
                if p.lower().endswith(".pdf") and 80_000 < sz < 40_000_000:
                    # Match either verified 26xxxxx O-Prize control number or explicit O-prize repo
                    m_t = re.search(r"(26\d{5})", fn + "/" + p + " " + r["desc"])
                    low_all = (fn + " " + p + " " + r["desc"]).lower()
                    if any(bad in low_all for bad in ("honorable", "h奖", "m奖", "meritorious", "problem_", "contest_ai_policy", "subprocess")):
                        continue
                    is_verified_o = (m_t and m_t.group(1) in oprize_2026_teams) or any(
                        ok in low_all for ok in ("outstanding", "o_prize", "o-prize", "o奖", "o_award")
                    )
                    if is_verified_o:
                        team_id = m_t.group(1) if m_t else re.sub(r"[^a-zA-Z0-9]", "", fn)[-7:]
                        prob = oprize_2026_teams.get(team_id, "C")
                        enc_p = "/".join(urllib.parse.quote(s) for s in p.split("/"))
                        found_2026.append({
                            "year": 2026,
                            "prob": prob,
                            "team": team_id,
                            "bytes": sz,
                            "url": f"https://raw.githubusercontent.com/{fn}/{br}/{enc_p}",
                            "paper_url": f"https://github.com/{fn}/blob/{br}/{enc_p}",
                            "github_url": f"https://github.com/{fn}",
                        })
                        print(f"[2026 O-PRIZE PDF FOUND!] {fn}/{p} (team={team_id})")
        except Exception as e:
            print(f"[2026 TREE WARN] {fn}: {e}")

    return found_2026


def process_one_pdf(spec: dict) -> list[dict]:
    team = spec["team"]
    year = spec["year"]
    prob = spec["prob"]
    url = spec["url"]
    paper_url = spec["paper_url"]
    github_url = spec["github_url"]

    if team in {"2504223", "2500759", "2203120", "2300348", "2508861"}:
        return []

    local_pdf = find_local_cached_pdf(team)
    downloaded_temp = False
    if local_pdf is None:
        dst = PDF_CACHE / f"mcm_{year}_{prob}_{team}.pdf"
        try:
            blob = http_get(url, timeout=65.0)
            if len(blob) < 50_000 or not blob.startswith(b"%PDF"):
                return []
            dst.write_bytes(blob)
            local_pdf = dst
            downloaded_temp = True
        except Exception as e:
            print(f"[DL SKIP] {year}-{prob} #{team}: {e}")
            return []

    team_crop_dir = CROP_DIR / f"{year}_{prob}_{team}"
    team_crop_dir.mkdir(parents=True, exist_ok=True)
    kept_items: list[dict] = []

    try:
        doc = fitz.open(str(local_pdf))
        title = extract_paper_title(
            doc, f"{year} MCM/ICM Problem {prob} Outstanding Winner (#{team})"
        )
        p2_txt = doc[1].get_text("text").strip() if len(doc) > 1 else ""
        is_scanned = len(p2_txt) < 40 and (len(doc) <= 2 or len(doc[2].get_text("text").strip()) < 40)

        max_pg = min(len(doc), 6)  # Pages 2..6 (indices 1..5) hold Our Work & main frameworks
        for pg_idx in range(1, max_pg):
            page = doc[pg_idx]
            page_kept_before = len(kept_items)
            if not is_scanned:
                extracted = _extract_page_candidates_pymupdf(page, pg_idx, team_crop_dir, dpi=250)
                for label, cap_txt, crop_p in extracted:
                    metrics = score_flowchart_image(crop_p, cap_txt, pg_idx + 1)
                    if metrics["keep"]:
                        kept_items.append({
                            "cand_id": f"{year}_{prob}_{team}_p{pg_idx+1}_{label.replace(' ','')}",
                            "year": year,
                            "prob": prob,
                            "team": team,
                            "title": title,
                            "figure_label": label,
                            "caption": cap_txt,
                            "page": pg_idx + 1,
                            "crop_path": str(crop_p),
                            "paper_url": paper_url,
                            "github_url": github_url,
                            "metrics": metrics,
                        })
                    else:
                        crop_p.unlink(missing_ok=True)

                # Also check standalone embedded diagram images on pages 2..5 if caption extractor missed it
                if len(kept_items) == page_kept_before and pg_idx <= 4:
                    pg_text = " ".join(page.get_text("text").split())
                    cap_hint = "Our Work Framework" if POS_CAP_RE.search(pg_text) else pg_text[:200]
                    for im_i, im_info in enumerate(page.get_image_info(hashes=False)):
                        bbox = fitz.Rect(im_info["bbox"])
                        if bbox.width < page.rect.width * 0.44 or bbox.height > page.rect.height * 0.85 or bbox.height < 95:
                            continue
                        # Render page clip around bbox at 250 DPI so alpha/CMYK/vector overlays composite cleanly!
                        pad_r = fitz.Rect(
                            max(page.rect.x0, bbox.x0 - 4),
                            max(page.rect.y0, bbox.y0 - 4),
                            min(page.rect.x1, bbox.x1 + 4),
                            min(page.rect.y1, bbox.y1 + 4),
                        )
                        pix = page.get_pixmap(clip=pad_r, dpi=250, alpha=False)
                        emb_p = team_crop_dir / f"emb_p{pg_idx+1}_{im_i+1}.png"
                        pix.save(str(emb_p))
                        metrics = score_flowchart_image(emb_p, cap_hint, pg_idx + 1)
                        if metrics["keep"] and metrics["score"] >= 50.0:
                            kept_items.append({
                                "cand_id": f"{year}_{prob}_{team}_p{pg_idx+1}_emb{im_i+1}",
                                "year": year,
                                "prob": prob,
                                "team": team,
                                "title": title,
                                "figure_label": "Figure 1 (Our Work)",
                                "caption": f"Overview workflow from {title}",
                                "page": pg_idx + 1,
                                "crop_path": str(emb_p),
                                "paper_url": paper_url,
                                "github_url": github_url,
                                "metrics": metrics,
                            })
                        else:
                            emb_p.unlink(missing_ok=True)
            else:
                if pg_idx <= 4:
                    imgs = page.get_images(full=True)
                    if imgs:
                        pix = fitz.Pixmap(doc, imgs[0][0])
                        if pix.n - pix.alpha > 3:
                            pix = fitz.Pixmap(fitz.csRGB, pix)
                        mode = "RGBA" if pix.alpha else "RGB"
                        pil_pg = Image.frombytes(mode, (pix.width, pix.height), pix.samples).convert("RGB")
                        scan_out = team_crop_dir / f"scan_p{pg_idx+1}.png"
                        cropped = extract_scanned_page_diagram(pil_pg, scan_out)
                        if cropped:
                            metrics = score_flowchart_image(cropped, "Our Work Framework", pg_idx + 1)
                            if metrics["keep"] and metrics["score"] >= 58.0:
                                kept_items.append({
                                    "cand_id": f"{year}_{prob}_{team}_scan_p{pg_idx+1}",
                                    "year": year,
                                    "prob": prob,
                                    "team": team,
                                    "title": title,
                                    "figure_label": "Figure 1 (Our Work)",
                                    "caption": f"{year} MCM/ICM Problem {prob} O-Prize workflow diagram.",
                                    "page": pg_idx + 1,
                                    "crop_path": str(cropped),
                                    "paper_url": paper_url,
                                    "github_url": github_url,
                                    "metrics": metrics,
                                })
                            else:
                                cropped.unlink(missing_ok=True)
        doc.close()
    except Exception as e:
        print(f"[PARSE WARN] {team}: {e}")
    finally:
        # Remove temporary downloaded PDF to keep workspace disk lean
        if downloaded_temp and local_pdf and local_pdf.parent == PDF_CACHE:
            local_pdf.unlink(missing_ok=True)

    kept_items.sort(key=lambda x: x["metrics"]["score"], reverse=True)
    # Remove non-winning candidate crops for this paper to keep disk clean
    for extra in kept_items[1:]:
        Path(extra["crop_path"]).unlink(missing_ok=True)
    return kept_items[:1]


def build_contact_sheets(candidates: list[dict], per_sheet: int = 16) -> list[str]:
    SHEET_DIR.mkdir(parents=True, exist_ok=True)
    for old in SHEET_DIR.glob("*.jpg"):
        old.unlink()

    cols = 4
    cell_w, cell_h = 460, 310
    header_h = 34
    sheets: list[str] = []

    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 16)
    except Exception:
        font = ImageFont.load_default()

    for s_idx in range(0, len(candidates), per_sheet):
        batch = candidates[s_idx : s_idx + per_sheet]
        rows = math.ceil(len(batch) / cols)
        canvas = Image.new("RGB", (cols * cell_w, rows * (cell_h + header_h)), (241, 245, 249))
        draw = ImageDraw.Draw(canvas)

        for i, item in enumerate(batch):
            r = i // cols
            c = i % cols
            x0 = c * cell_w
            y0 = r * (cell_h + header_h)

            draw.rectangle([x0 + 2, y0 + 2, x0 + cell_w - 3, y0 + header_h - 2], fill=(15, 23, 42))
            label_txt = f"[{s_idx + i}] {item['year']}-{item['prob']} #{item['team']} (s={item['metrics']['score']:.0f})"
            draw.text((x0 + 8, y0 + 8), label_txt, fill=(255, 255, 255), font=font)

            draw.rectangle(
                [x0 + 2, y0 + header_h, x0 + cell_w - 3, y0 + header_h + cell_h - 3],
                fill=(255, 255, 255),
                outline=(203, 213, 225),
            )
            with Image.open(item["crop_path"]) as im:
                rgb = im.convert("RGB")
                rgb.thumbnail((cell_w - 14, cell_h - 14), Image.Resampling.LANCZOS)
                px = x0 + (cell_w - rgb.width) // 2
                py = y0 + header_h + (cell_h - rgb.height) // 2
                canvas.paste(rgb, (px, py))

        sp = SHEET_DIR / f"sheet_{len(sheets) + 1}.jpg"
        canvas.save(sp, quality=88)
        sheets.append(str(sp))
    return sheets


def main() -> None:
    PDF_CACHE.mkdir(parents=True, exist_ok=True)
    CROP_DIR.mkdir(parents=True, exist_ok=True)

    disc = json.loads((WORK_DIR / "discovery_index.json").read_text(encoding="utf-8"))
    jack_pdfs = disc.get("jackksonns_pdfs", [])

    targets: list[dict] = []
    for m in jack_pdfs:
        sz = m.get("bytes", 0)
        if 60_000 < sz <= 46_000_000:
            targets.append({
                "year": m["year"],
                "prob": m["prob"],
                "team": m["team"],
                "bytes": sz,
                "url": m["url"],
                "paper_url": f"https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/{m['path']}",
                "github_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers",
            })

    # Discover 2026 verified O-Prize PDFs
    targets_2026 = discover_2026_oprize_repos()
    targets.extend(targets_2026)

    # Sort smallest PDFs first within balanced round-robin across years so all years progress fast
    targets.sort(key=lambda x: (x["bytes"] > 16_000_000, x["bytes"], x["year"]))
    print(
        f"Total O-Prize PDFs queued: {len(targets)} -> "
        + str({yr: sum(1 for t in targets if t["year"] == yr) for yr in sorted({t["year"] for t in targets})})
    )

    all_kept: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = {ex.submit(process_one_pdf, t): t for t in targets}
        done_cnt = 0
        for fut in concurrent.futures.as_completed(futs):
            done_cnt += 1
            res = fut.result()
            if res:
                all_kept.extend(res)
                r0 = res[0]
                print(
                    f"[{done_cnt}/{len(targets)}] +KEEP {r0['year']}-{r0['prob']} #{r0['team']} "
                    f"score={r0['metrics']['score']} | {r0['figure_label']} | {r0['caption'][:52]}",
                    flush=True,
                )
            elif done_cnt % 20 == 0:
                print(f"[{done_cnt}/{len(targets)}] scanned...", flush=True)

    all_kept.sort(key=lambda x: (-x["year"], -x["metrics"]["score"]))
    sheets = build_contact_sheets(all_kept, per_sheet=16)

    out_manifest = {
        "total_candidates": len(all_kept),
        "by_year": {yr: sum(1 for x in all_kept if x["year"] == yr) for yr in sorted({x["year"] for x in all_kept})},
        "sheets": sheets,
        "candidates": all_kept,
    }
    (WORK_DIR / "harvest_manifest.json").write_text(
        json.dumps(out_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"DONE! Extracted {len(all_kept)} high-aesthetic candidate flowcharts across {len(sheets)} contact sheets.")
    print("By year:", out_manifest["by_year"])


if __name__ == "__main__":
    main()
