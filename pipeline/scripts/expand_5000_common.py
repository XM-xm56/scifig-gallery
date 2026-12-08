from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from PIL import Image
from scipy.fft import dct

ROOT_DIR = Path(__file__).resolve().parents[2]
CATALOG_PATH = ROOT_DIR / "web" / "public" / "seed" / "catalog.json"
CACHE_DIR = ROOT_DIR / "pipeline" / ".cache" / "expand_5000"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
EXISTING_INDEX_PATH = CACHE_DIR / "existing_index.json"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0 Safari/537.36"


def norm_title(title: str | None) -> str:
    if not title:
        return ""
    s = re.sub(r"\.pdf$", "", title.strip(), flags=re.IGNORECASE)
    # Strip LaTeX math escapes common in filenames
    s = re.sub(r"\$[^$]*\$", " ", s)
    s = re.sub(r"[^a-z0-9]+", "", s.lower())
    return s


def norm_doi(doi: str | None) -> str:
    if not doi:
        return ""
    s = doi.strip().lower()
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s)
    return s.strip("/")


def extract_openreview_id(url: str | None) -> str:
    if not url:
        return ""
    m = re.search(r"openreview\.net/(?:forum|pdf)\?id=([A-Za-z0-9_-]+)", url)
    return m.group(1) if m else ""


def det_uuid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"scifig-v2:{key}"))


def compute_image_hashes(img_path: Path) -> tuple[str, int, int, int, int]:
    """Return (sha256, dhash64, phash64, width, height)."""
    raw = img_path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    with Image.open(img_path) as im:
        w, h = im.size
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[3])
            gray = bg.convert("L")
        else:
            gray = im.convert("L")

        # 64-bit dHash (9x8)
        g_d = np.asarray(gray.resize((9, 8), Image.Resampling.BILINEAR), dtype=np.int16)
        diff = g_d[:, 1:] > g_d[:, :-1]
        dhash = 0
        for bit in diff.flatten():
            dhash = (dhash << 1) | int(bool(bit))

        # 64-bit DCT pHash (32x32 -> top-left 8x8 excluding DC)
        g_p = np.asarray(gray.resize((32, 32), Image.Resampling.BILINEAR), dtype=np.float32)
        dct_2d = dct(dct(g_p.T, norm="ortho").T, norm="ortho")
        low = dct_2d[:8, :8].flatten()
        med = float(np.median(low[1:]))
        phash = 0
        for val in low:
            phash = (phash << 1) | int(val > med)

    return sha, dhash, phash, w, h


def hamming64(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def compute_visual_quality(img_path: Path, allow_colorful_maps: bool = False) -> tuple[bool, float, dict[str, Any]]:
    """
    Evaluate publication-grade schematic/diagram visual aesthetics.
    Rejects:
      - Low resolution or extreme skinny strips
      - Nearly blank images or pitch-dark natural photos
      - Monochrome black-and-white text walls / equations / dull B&W plots
    Returns (passed, score_0_to_100, metrics).
    """
    try:
        with Image.open(img_path) as im:
            w, h = im.size
            if w < 580 or h < 200 or (w * h) < 155000:
                return False, 0.0, {"reason": f"too_small_{w}x{h}"}
            aspect = w / max(1, h)
            if aspect < 0.48 or aspect > 4.4:
                return False, 0.0, {"reason": f"bad_aspect_{aspect:.2f}"}

            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                rgba = im.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[3])
                rgb = bg
            else:
                rgb = im.convert("RGB")

            small = rgb.copy()
            small.thumbnail((320, 320), Image.Resampling.BILINEAR)
            arr = np.asarray(small, dtype=np.float32) / 255.0
    except Exception as e:
        return False, 0.0, {"reason": f"decode_err:{e}"}

    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin
    sat = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    white_ratio = float(np.mean((lum > 0.94) & (sat < 0.06)))
    dark_ratio = float(np.mean(lum < 0.18))
    colored_ratio = float(np.mean((sat > 0.10) & (lum > 0.15) & (lum < 0.97)))
    rich_color_ratio = float(np.mean((sat > 0.18) & (lum > 0.20) & (lum < 0.95)))

    # Distinct hue diversity among colored pixels (12 hue bins)
    hue_bins = 0
    if colored_ratio > 0.02:
        mask = (sat > 0.12) & (lum > 0.15) & (lum < 0.96)
        rm, gm, bm = r[mask], g[mask], b[mask]
        dm = delta[mask] + 1e-6
        cm = cmax[mask]
        h_val = np.zeros_like(rm)
        idx_r = cm == rm
        idx_g = (cm == gm) & (~idx_r)
        idx_b = (~idx_r) & (~idx_g)
        h_val[idx_r] = ((gm[idx_r] - bm[idx_r]) / dm[idx_r]) % 6.0
        h_val[idx_g] = ((bm[idx_g] - rm[idx_g]) / dm[idx_g]) + 2.0
        h_val[idx_b] = ((rm[idx_b] - gm[idx_b]) / dm[idx_b]) + 4.0
        h_val = (h_val / 6.0) % 1.0
        hist, _ = np.histogram(h_val, bins=12, range=(0.0, 1.0))
        hue_bins = int(np.sum(hist > max(15, int(len(h_val) * 0.03))))

    # Structural sharpness / edge energy (diagrams have crisp horizontal/vertical edges)
    gx = np.abs(np.diff(lum, axis=1))
    gy = np.abs(np.diff(lum, axis=0))
    edge_density = float(0.5 * (np.mean(gx > 0.08) + np.mean(gy > 0.08)))
    # Axis-aligned edge ratio (boxes/cards/arrows have strong axis-aligned structure)
    strong_h = float(np.mean(gy > 0.12))
    strong_v = float(np.mean(gx > 0.12))

    # Reject rules
    if white_ratio > 0.955:
        return False, 0.0, {"reason": "too_blank", "white_ratio": white_ratio}
    if not allow_colorful_maps and white_ratio < 0.18:
        return False, 0.0, {"reason": "too_dark_or_photo", "white_ratio": white_ratio}
    if dark_ratio > 0.45:
        return False, 0.0, {"reason": "too_dark", "dark_ratio": dark_ratio}
    if colored_ratio < 0.045:
        return False, 0.0, {"reason": "monochrome_or_plain_text", "colored_ratio": colored_ratio}
    if edge_density < 0.015:
        return False, 0.0, {"reason": "too_smooth_or_empty", "edge_density": edge_density}
    if edge_density > 0.36:
        return False, 0.0, {"reason": "noisy_or_dense_photo", "edge_density": edge_density}

    # Composite aesthetic score [0..100]
    score = 45.0
    # Resolution bonus (sweet spot >= 1100px wide)
    score += min(15.0, (min(w, 2000) - 600) / 1400.0 * 15.0)
    # Clean paper background sweet spot (0.35..0.82)
    if 0.32 <= white_ratio <= 0.84:
        score += 12.0
    elif 0.22 <= white_ratio <= 0.90:
        score += 6.0
    # Colorfulness sweet spot (modern pastel/flat-card diagrams: 10%..55% colored)
    if 0.10 <= colored_ratio <= 0.58:
        score += 14.0
    elif 0.06 <= colored_ratio <= 0.72:
        score += 8.0
    # Multi-color semantic coding (2 to 6 distinct hues is ideal; 1 hue is dull)
    if 2 <= hue_bins <= 7:
        score += 10.0
    elif hue_bins >= 8:
        score += 6.0
    else:
        score += 2.0
    # Crisp vector-like edges (0.04..0.20)
    if 0.035 <= edge_density <= 0.22:
        score += 8.0
    else:
        score += 3.0
    # Balanced aspect ratio for paper figures (1.1..2.8)
    if 1.1 <= aspect <= 2.9:
        score += 6.0
    elif 0.8 <= aspect <= 3.4:
        score += 3.0

    # Slight penalty for extremely garish high-saturation rainbow clutter
    if rich_color_ratio > 0.55 and hue_bins >= 9:
        score -= 6.0

    score = round(min(100.0, max(0.0, score)), 2)
    return True, score, {
        "w": w,
        "h": h,
        "aspect": round(aspect, 3),
        "white_ratio": round(white_ratio, 3),
        "colored_ratio": round(colored_ratio, 3),
        "hue_bins": hue_bins,
        "edge_density": round(edge_density, 3),
        "strong_hv": round(strong_h + strong_v, 3),
    }


def download_resumable(url: str, dest: Path, max_retries: int = 45) -> Path:
    """Download a potentially large file with HTTP Range resume."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    if dest.exists() and dest.stat().st_size > 0:
        return dest

    for attempt in range(1, max_retries + 1):
        existing_bytes = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": UA}
        if existing_bytes > 0:
            headers["Range"] = f"bytes={existing_bytes}-"
        try:
            with httpx.Client(headers=headers, timeout=httpx.Timeout(25.0, read=45.0), follow_redirects=True) as client:
                with client.stream("GET", url) as resp:
                    if resp.status_code == 416:
                        part.rename(dest)
                        return dest
                    if resp.status_code not in (200, 206):
                        raise RuntimeError(f"HTTP {resp.status_code} for {url}")
                    mode = "ab" if (resp.status_code == 206 and existing_bytes > 0) else "wb"
                    total_len = resp.headers.get("content-length")
                    expected = (existing_bytes + int(total_len)) if (total_len and mode == "ab") else (int(total_len) if total_len else None)
                    with open(part, mode) as f:
                        for chunk in resp.iter_bytes(chunk_size=262144):
                            if chunk:
                                f.write(chunk)
                    actual = part.stat().st_size
                    if expected is not None and actual < expected:
                        raise RuntimeError(f"Incomplete download {actual}/{expected}")
                    part.rename(dest)
                    return dest
        except Exception as e:
            print(f"  [retry {attempt}/{max_retries}] {dest.name}: {e}", flush=True)
            time.sleep(min(4.0, 1.0 + 0.5 * (attempt % 5)))
    raise RuntimeError(f"Failed to download {url} after {max_retries} attempts")


class DedupRegistry:
    """3-layer deduplication: Metadata (title/DOI/OpenReview) + SHA256 + 64-bit dHash/pHash."""

    def __init__(self) -> None:
        self.titles: set[str] = set()
        self.dois: set[str] = set()
        self.openreview_ids: set[str] = set()
        self.external_ids: set[str] = set()
        self.sha256s: set[str] = set()
        self.dhashes: list[int] = []
        self.phashes: list[int] = []

    @classmethod
    def from_index_file(cls, path: Path) -> "DedupRegistry":
        reg = cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        reg.titles = set(data["titles"])
        reg.dois = set(data["dois"])
        reg.openreview_ids = set(data["openreview_ids"])
        reg.external_ids = set(data["external_ids"])
        reg.sha256s = set(data["sha256s"])
        reg.dhashes = [int(x) for x in data["dhashes"]]
        reg.phashes = [int(x) for x in data["phashes"]]
        return reg

    def is_metadata_dup(
        self,
        title: str | None = None,
        doi: str | None = None,
        openreview_id: str | None = None,
        external_id: str | None = None,
    ) -> str | None:
        nt = norm_title(title)
        if nt and len(nt) >= 12 and nt in self.titles:
            return "dup_title"
        nd = norm_doi(doi)
        if nd and nd in self.dois:
            return "dup_doi"
        if openreview_id and openreview_id in self.openreview_ids:
            return "dup_openreview"
        if external_id and external_id in self.external_ids:
            return "dup_external_id"
        return None

    def is_visual_dup(self, sha256: str, dhash: int, phash: int, threshold: int = 6) -> str | None:
        if sha256 in self.sha256s:
            return "dup_sha256"
        for dh in self.dhashes:
            if hamming64(dhash, dh) <= threshold:
                return "dup_dhash"
        for ph in self.phashes:
            if hamming64(phash, ph) <= threshold:
                return "dup_phash"
        return None

    def register(
        self,
        title: str | None = None,
        doi: str | None = None,
        openreview_id: str | None = None,
        external_id: str | None = None,
        sha256: str | None = None,
        dhash: int | None = None,
        phash: int | None = None,
    ) -> None:
        nt = norm_title(title)
        if nt and len(nt) >= 12:
            self.titles.add(nt)
        nd = norm_doi(doi)
        if nd:
            self.dois.add(nd)
        if openreview_id:
            self.openreview_ids.add(openreview_id)
        if external_id:
            self.external_ids.add(external_id)
        if sha256:
            self.sha256s.add(sha256)
        if dhash is not None:
            self.dhashes.append(dhash)
        if phash is not None:
            self.phashes.append(phash)


def _hash_one(path_str: str) -> tuple[str, int, int] | None:
    p = Path(path_str)
    if not p.exists():
        return None
    try:
        sha, dh, ph, _, _ = compute_image_hashes(p)
        return sha, dh, ph
    except Exception:
        return None


def build_existing_index(force: bool = False) -> Path:
    if EXISTING_INDEX_PATH.exists() and not force:
        return EXISTING_INDEX_PATH
    t0 = time.time()
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    titles: set[str] = set()
    dois: set[str] = set()
    openreview_ids: set[str] = set()
    external_ids: set[str] = set()
    img_paths: list[str] = []

    for item in catalog:
        nt = norm_title(item.get("paper_title"))
        if nt and len(nt) >= 12:
            titles.add(nt)
        ext = str(item.get("external_id") or "")
        if ext:
            external_ids.add(ext)
            if ext.startswith("doi:"):
                dois.add(norm_doi(ext[4:]))
        purl = str(item.get("paper_url") or "")
        if "doi.org/" in purl:
            dois.add(norm_doi(purl))
        or_id = extract_openreview_id(purl)
        if or_id:
            openreview_ids.add(or_id)
        rel = item.get("hd_url") or item.get("thumb_url") or ""
        if rel:
            img_paths.append(str(ROOT_DIR / "web" / "public" / rel.lstrip("/")))

    workers = min(12, max(2, os.cpu_count() or 4))
    sha256s: list[str] = []
    dhashes: list[int] = []
    phashes: list[int] = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for res in ex.map(_hash_one, img_paths, chunksize=32):
            if res is not None:
                sha, dh, ph = res
                sha256s.append(sha)
                dhashes.append(dh)
                phashes.append(ph)

    payload = {
        "count": len(catalog),
        "titles": sorted(titles),
        "dois": sorted(dois),
        "openreview_ids": sorted(openreview_ids),
        "external_ids": sorted(external_ids),
        "sha256s": sorted(set(sha256s)),
        "dhashes": dhashes,
        "phashes": phashes,
    }
    EXISTING_INDEX_PATH.write_text(json.dumps(payload), encoding="utf-8")
    print(
        f"Built existing dedup index: {len(catalog)} items | {len(titles)} titles | "
        f"{len(sha256s)} image hashes in {time.time() - t0:.1f}s",
        flush=True,
    )
    return EXISTING_INDEX_PATH


if __name__ == "__main__":
    build_existing_index(force=True)
