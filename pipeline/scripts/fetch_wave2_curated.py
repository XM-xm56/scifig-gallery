from __future__ import annotations

import concurrent.futures
import html as html_lib
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
WAVE2_DIR = ROOT_DIR / "pipeline" / ".cache" / "wave2_batch"
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0 Safari/537.36",
}

WAVE2_REPOS = [
    # ==================== Top Journals (Nature / Science / IEEE) ====================
    {
        "repo": "bowang-lab/MedSAM",
        "category": "journal",
        "venue": "Nature Communications",
        "year": 2024,
        "award": "Highly Cited",
        "title": "Segment anything in medical images (MedSAM)",
        "paper_url": "https://doi.org/10.1038/s41467-024-44824-z",
    },
    {
        "repo": "bowang-lab/scGPT",
        "category": "journal",
        "venue": "Nature Methods",
        "year": 2024,
        "award": "Highly Cited",
        "title": "scGPT: toward building a foundation model for single-cell multi-omics using generative AI",
        "paper_url": "https://doi.org/10.1038/s41592-024-02201-0",
    },
    {
        "repo": "mims-harvard/TxGNN",
        "category": "journal",
        "venue": "Nature Medicine",
        "year": 2024,
        "award": None,
        "title": "A foundation model for clinician-centered drug repurposing (TxGNN)",
        "paper_url": "https://doi.org/10.1038/s41591-024-03233-x",
    },
    {
        "repo": "mahmoodlab/CONCH",
        "category": "journal",
        "venue": "Nature Medicine",
        "year": 2024,
        "award": None,
        "title": "A visual-language foundation model for computational pathology (CONCH)",
        "paper_url": "https://doi.org/10.1038/s41591-024-02856-4",
    },
    {
        "repo": "mahmoodlab/CLAM",
        "category": "journal",
        "venue": "Nature Biomedical Engineering",
        "year": 2021,
        "award": "Highly Cited",
        "title": "Data-efficient and weakly supervised computational pathology on whole-slide images (CLAM)",
        "paper_url": "https://doi.org/10.1038/s41551-020-00682-w",
    },
    {
        "repo": "yuyangw/MolCLR",
        "category": "journal",
        "venue": "Nature Machine Intelligence",
        "year": 2022,
        "award": "Highly Cited",
        "title": "Molecular contrastive learning of representations via graph neural networks (MolCLR)",
        "paper_url": "https://doi.org/10.1038/s42256-022-00447-x",
    },
    {
        "repo": "QIFEIDONG/STAGATE",
        "category": "journal",
        "venue": "Nature Communications",
        "year": 2022,
        "award": "Highly Cited",
        "title": "Deciphering spatial domains from spatially resolved transcriptomics with an adaptive graph attention auto-encoder (STAGATE)",
        "paper_url": "https://doi.org/10.1038/s41467-022-29439-6",
    },
    {
        "repo": "TencentAILabHealthcare/scBERT",
        "category": "journal",
        "venue": "Nature Machine Intelligence",
        "year": 2022,
        "award": None,
        "title": "scBERT as a large-scale pretrained deep language model for cell type annotation of single-cell RNA-seq data",
        "paper_url": "https://doi.org/10.1038/s42256-022-00534-z",
    },
    {
        "repo": "OpenGVLab/InternVL",
        "category": "journal",
        "venue": "IEEE TPAMI / CVPR Oral",
        "year": 2024,
        "award": "Oral",
        "title": "InternVL: Scaling up Vision Foundation Models and Aligning for Generic Visual-Linguistic Tasks",
        "paper_url": "https://arxiv.org/abs/2312.14238",
    },
    # ==================== Latest 2025-2026 & Classic Top Conferences ====================
    {
        "repo": "deepseek-ai/DeepSeek-V3",
        "category": "conference",
        "venue": "ACL / Tech Report",
        "year": 2025,
        "award": "Best Paper Track",
        "title": "DeepSeek-V3 Technical Report: Multi-Head Latent Attention & Auxiliary-Loss-Free MoE",
        "paper_url": "https://arxiv.org/abs/2412.19437",
    },
    {
        "repo": "Wan-Video/Wan2.1",
        "category": "conference",
        "venue": "CVPR",
        "year": 2025,
        "award": None,
        "title": "Wan: Open and Advanced Large-Scale Video Generative Models",
        "paper_url": "https://arxiv.org/abs/2503.20314",
    },
    {
        "repo": "KwaiVGI/LivePortrait",
        "category": "conference",
        "venue": "CVPR",
        "year": 2025,
        "award": None,
        "title": "LivePortrait: Efficient Portrait Animation with Stitching and Retargeting Control",
        "paper_url": "https://arxiv.org/abs/2407.03168",
    },
    {
        "repo": "MzeroMiko/VMamba",
        "category": "conference",
        "venue": "NeurIPS",
        "year": 2024,
        "award": None,
        "title": "VMamba: Visual State Space Model with 2D Selective Scan (SS2D)",
        "paper_url": "https://arxiv.org/abs/2401.10166",
    },
    {
        "repo": "OSU-NLP-Group/HippoRAG",
        "category": "conference",
        "venue": "NeurIPS",
        "year": 2024,
        "award": None,
        "title": "HippoRAG: Neurobiologically Inspired Long-Term Memory for Large Language Models",
        "paper_url": "https://arxiv.org/abs/2405.14831",
    },
    {
        "repo": "princeton-nlp/SWE-agent",
        "category": "conference",
        "venue": "NeurIPS",
        "year": 2024,
        "award": None,
        "title": "SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering",
        "paper_url": "https://arxiv.org/abs/2405.15793",
    },
    {
        "repo": "ShishirPatil/gorilla",
        "category": "conference",
        "venue": "NeurIPS",
        "year": 2024,
        "award": None,
        "title": "Gorilla: Large Language Model Connected with Massive APIs",
        "paper_url": "https://arxiv.org/abs/2305.15334",
    },
    {
        "repo": "facebookresearch/detr",
        "category": "conference",
        "venue": "ECCV",
        "year": 2020,
        "award": "Oral Classic",
        "title": "End-to-End Object Detection with Transformers (DETR)",
        "paper_url": "https://arxiv.org/abs/2005.12872",
    },
    {
        "repo": "swz30/Restormer",
        "category": "conference",
        "venue": "CVPR",
        "year": 2022,
        "award": "Oral",
        "title": "Restormer: Efficient Transformer for High-Resolution Image Restoration",
        "paper_url": "https://arxiv.org/abs/2111.09881",
    },
    {
        "repo": "salesforce/BLIP",
        "category": "conference",
        "venue": "ICML",
        "year": 2022,
        "award": "Oral",
        "title": "BLIP: Bootstrapping Language-Image Pre-training for Unified Vision-Language Understanding and Generation",
        "paper_url": "https://arxiv.org/abs/2201.12086",
    },
    {
        "repo": "thuml/TimesNet",
        "category": "conference",
        "venue": "ICLR",
        "year": 2023,
        "award": "Notable Top 5%",
        "title": "TimesNet: Temporal 2D-Variation Modeling for General Time Series Analysis",
        "paper_url": "https://arxiv.org/abs/2210.02186",
    },
    {
        "repo": "thuml/Autoformer",
        "category": "conference",
        "venue": "NeurIPS",
        "year": 2021,
        "award": None,
        "title": "Autoformer: Decomposition Transformers with Auto-Correlation for Long-Term Series Forecasting",
        "paper_url": "https://arxiv.org/abs/2106.13008",
    },
]

SKIP_RE = re.compile(
    r"(shields\.io|badge|logo|banner|icon|star-history|colab|demo\.gif|\.gif|\.mp4|\.webm|\.svg|wechat|qr|sponsor|avatar|license|favicon|button|discord|twitter|hf\.co/spaces)",
    re.IGNORECASE,
)
HINT_RE = re.compile(
    r"(teaser|motivation|overview|framework|architecture|pipeline|workflow|method|model|diagram|system|concept|fig1|fig_1|fig2|fig_2|main|structure|network|block|medsam|scgpt|txgnn|conch|clam|molclr|stagate|detr|restormer|blip|timesnet|autoformer|vmamba|hippo|mla|moe)",
    re.IGNORECASE,
)
MD_IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_IMG_RE = re.compile(r"<img\b[^>]*?\bsrc=[\"']([^\"']+)[\"'][^>]*>", re.IGNORECASE)
CANON_RE = re.compile(r"data-canonical-src=[\"']([^\"']+)[\"']", re.IGNORECASE)


def _http_get(url: str, timeout: float = 28.0) -> bytes:
    req = urllib.request.Request(url, headers=UA, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return r.read()


def _detect_lic(text: str) -> tuple[str, str]:
    up = text.upper()
    if "MIT LICENSE" in up or "PERMISSION IS HEREBY GRANTED, FREE OF CHARGE" in up:
        return "MIT", "open_hd"
    if "APACHE LICENSE" in up and "VERSION 2.0" in up:
        return "Apache-2.0", "open_hd"
    if "REDISTRIBUTION AND USE IN SOURCE AND BINARY FORMS" in up:
        return "BSD-3-Clause", "open_hd"
    if "CREATIVE COMMONS ATTRIBUTION 4.0" in up and "NONCOMMERCIAL" not in up:
        return "CC-BY-4.0", "open_hd"
    return "github-copyrighted", "restricted_preview"


def _resolve_url(src: str, owner: str, repo: str, branch: str) -> str:
    s = html_lib.unescape(src.strip())
    if s.startswith("//"):
        s = "https:" + s
    if s.startswith("https://github.com/") and ("/blob/" in s or "/raw/" in s):
        m = re.match(r"https?://github\.com/([^/]+)/([^/]+)/(?:blob|raw)/([^/]+)/(.+)", s)
        if m:
            o, r, br, rel = m.groups()
            return f"https://raw.githubusercontent.com/{o}/{r}/{br}/{rel.split('?')[0]}"
    if s.startswith("http://") or s.startswith("https://"):
        return s
    if s.startswith("/"):
        # GitHub rendered HTML relative image path like /owner/repo/raw/branch/path
        m = re.match(r"^/([^/]+)/([^/]+)/(?:blob|raw)/([^/]+)/(.+)", s)
        if m:
            o, r, br, rel = m.groups()
            return f"https://raw.githubusercontent.com/{o}/{r}/{br}/{rel.split('?')[0]}"
        s = s.lstrip("/")
    rel = s.lstrip("./").split("?")[0]
    return urllib.parse.urljoin(f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/", rel)


def _list_repo_subdir_images(owner: str, repo: str, branch: str) -> list[str]:
    found: list[str] = []
    for sub in ("assets", "figs", "figures", "images", "docs", "img", "pic"):
        try:
            page = _http_get(f"https://github.com/{owner}/{repo}/tree/{branch}/{sub}", 14.0).decode("utf-8", errors="ignore")
            for m in re.finditer(r'"path":"([^"]+\.(?:png|jpg|jpeg|webp))"', page, re.IGNORECASE):
                rel = m.group(1)
                if not SKIP_RE.search(rel):
                    found.append(f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{rel}")
        except Exception:  # noqa: BLE001
            continue
        if len(found) >= 6:
            break
    return found


def fetch_venue(spec: dict) -> dict:
    owner, repo = spec["repo"].split("/", 1)
    used_branch = "main"
    readme_text = ""
    for br in ("main", "master"):
        for fn in ("README.md", "readme.md", "README_EN.md"):
            try:
                txt = _http_get(f"https://raw.githubusercontent.com/{owner}/{repo}/{br}/{fn}", 15.0).decode("utf-8", errors="ignore")
                if len(txt) > 40:
                    readme_text += "\n" + txt
                    used_branch = br
                    break
            except Exception:  # noqa: BLE001
                continue
        if readme_text:
            break

    # Also grab rendered repo main page for user-attachments / camo / default branch discovery
    repo_html = ""
    try:
        repo_html = _http_get(f"https://github.com/{owner}/{repo}", 18.0).decode("utf-8", errors="ignore")
        m_br = re.search(r'"defaultBranch":"([^"]+)"', repo_html)
        if m_br and not readme_text:
            used_branch = m_br.group(1)
    except Exception:  # noqa: BLE001
        pass

    lic_code, access_tier = "github-copyrighted", "restricted_preview"
    for lic_fn in ("LICENSE", "LICENSE.txt", "LICENSE.md"):
        try:
            lic_txt = _http_get(f"https://raw.githubusercontent.com/{owner}/{repo}/{used_branch}/{lic_fn}", 10.0).decode("utf-8", errors="ignore")
            lic_code, access_tier = _detect_lic(lic_txt)
            break
        except Exception:  # noqa: BLE001
            continue

    cands: list[tuple[int, int, str]] = []
    seen: set[str] = set()

    def _add(raw_link: str, context: str, order: int) -> None:
        if SKIP_RE.search(raw_link):
            return
        u = _resolve_url(raw_link, owner, repo, used_branch)
        if SKIP_RE.search(u) or u in seen:
            return
        seen.add(u)
        prio = 0 if HINT_RE.search(f"{context} {raw_link}") else 1
        cands.append((prio, order, u))

    idx = 0
    for alt, link in MD_IMG_RE.findall(readme_text):
        _add(link, alt, idx)
        idx += 1
    for link in HTML_IMG_RE.findall(readme_text):
        _add(link, "", idx)
        idx += 1
    for link in CANON_RE.findall(repo_html):
        _add(link, "", idx)
        idx += 1
    for link in HTML_IMG_RE.findall(repo_html):
        if any(k in link for k in ("raw", "blob", "user-attachments", "user-images", "camo.githubusercontent")):
            _add(link, "", idx)
            idx += 1

    if len(cands) < 2:
        for sub_u in _list_repo_subdir_images(owner, repo, used_branch):
            _add(sub_u, sub_u, idx)
            idx += 1

    cands.sort(key=lambda x: (x[0], x[1]))
    out_dir = WAVE2_DIR / "venues" / f"{owner}__{repo}"
    out_dir.mkdir(parents=True, exist_ok=True)

    saved: list[str] = []
    for _, _, u in cands[:6]:
        if len(saved) >= 3:
            break
        try:
            blob = _http_get(u, 22.0)
            if len(blob) < 18_000:
                continue
            ext = ".png"
            if blob[:3] == b"\xff\xd8\xff":
                ext = ".jpg"
            elif blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
                ext = ".webp"
            elif blob[:8] != b"\x89PNG\r\n\x1a\n":
                continue
            fp = out_dir / f"cand_{len(saved) + 1}{ext}"
            fp.write_bytes(blob)
            saved.append(str(fp))
        except Exception:  # noqa: BLE001
            continue

    res = dict(spec)
    res.update({
        "github_url": f"https://github.com/{owner}/{repo}",
        "license_code": lic_code,
        "access_tier": access_tier,
        "saved_files": saved,
    })
    print(f"[VENUE] {spec['repo']:32s} -> {len(saved)} saved ({lic_code})")
    return res


def fetch_2024_clean_oprize_pdfs() -> list[dict]:
    """Download a few 2024 Official O-Prize PDFs from Jackksonns/MCM-ICM-Outstanding-Papers to find a 100% watermark-free 2024 flowchart."""
    out_dir = WAVE2_DIR / "mcm_2024"
    out_dir.mkdir(parents=True, exist_ok=True)
    saved_pdfs: list[dict] = []
    for prob in ("A", "B", "D", "E", "F"):
        try:
            html = _http_get(f"https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/tree/main/2024/{prob}", 15.0).decode("utf-8", errors="ignore")
            pdfs = sorted(set(re.findall(r'"name":"(24\d{5}\.pdf)"', html)))
            for pdf_name in pdfs[:2]:
                team = pdf_name[:-4]
                if team in ("2400996", "2401298", "2413552"):
                    continue
                raw_u = f"https://raw.githubusercontent.com/Jackksonns/MCM-ICM-Outstanding-Papers/main/2024/{prob}/{pdf_name}"
                blob = _http_get(raw_u, 30.0)
                if 200_000 < len(blob) < 8_500_000:
                    fp = out_dir / f"mcm_2024_{prob}_{team}.pdf"
                    fp.write_bytes(blob)
                    saved_pdfs.append({
                        "year": 2024,
                        "prob": prob,
                        "team": team,
                        "award": "O-Prize",
                        "paper_url": f"https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2024/{prob}/{pdf_name}",
                        "github_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers",
                        "local_pdf": str(fp),
                    })
                    print(f"[MCM-2024] {prob}/{pdf_name} -> {len(blob)//1024} KB")
                    if len(saved_pdfs) >= 5:
                        return saved_pdfs
        except Exception as e:  # noqa: BLE001
            print(f"[MCM-2024] skip {prob}: {e}")
    return saved_pdfs


def main() -> None:
    WAVE2_DIR.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        venues = list(ex.map(fetch_venue, WAVE2_REPOS))
    mcm_2024 = fetch_2024_clean_oprize_pdfs()
    manifest = {"venues": venues, "mcm_2024": mcm_2024}
    (WAVE2_DIR / "wave2_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    total_imgs = sum(len(v["saved_files"]) for v in venues)
    print(f"Done! Downloaded {total_imgs} venue images and {len(mcm_2024)} 2024 O-Prize PDFs.")


if __name__ == "__main__":
    main()
