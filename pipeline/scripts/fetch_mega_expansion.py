from __future__ import annotations

import concurrent.futures
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
MEGA_DIR = ROOT_DIR / "pipeline" / ".cache" / "mega_batch"
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
}

MEGA_VENUES = [
    # ==================== Top Journals (Science / Nature Portfolio / IEEE) ====================
    {
        "repo": "google-deepmind/graphcast",
        "category": "journal",
        "venue": "Science",
        "year": 2023,
        "award": "Cover / Breakthrough",
        "title": "Learning skillful medium-range global weather forecasting (GraphCast)",
        "paper_url": "https://doi.org/10.1126/science.adi2336",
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
        "repo": "TencentAILabHealthcare/scBERT",
        "category": "journal",
        "venue": "Nature Machine Intelligence",
        "year": 2022,
        "award": None,
        "title": "scBERT as a large-scale pretrained deep language model for cell type annotation of single-cell RNA-seq data",
        "paper_url": "https://doi.org/10.1038/s42256-022-00534-z",
    },
    {
        "repo": "QIFEIDONG/STAGATE",
        "category": "journal",
        "venue": "Nature Communications",
        "year": 2022,
        "award": "Highly Cited",
        "title": "Deciphering spatial domains from spatially resolved transcriptomics with an adaptive graph attention auto-encoder",
        "paper_url": "https://doi.org/10.1038/s41467-022-29439-6",
    },
    {
        "repo": "theislab/cellrank",
        "category": "journal",
        "venue": "Nature Methods",
        "year": 2024,
        "award": None,
        "title": "CellRank 2: unified fate mapping in multiview single-cell data",
        "paper_url": "https://doi.org/10.1038/s41592-024-02303-9",
    },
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
        "repo": "cszn/SCUNet",
        "category": "journal",
        "venue": "MIR / IEEE TPAMI",
        "year": 2023,
        "award": None,
        "title": "Practical Blind Image Denoising via Swin-Conv-UNet and Data Synthesis",
        "paper_url": "https://arxiv.org/abs/2203.13278",
    },
    # ==================== 2025 - 2026 Latest SOTA Conferences ====================
    {
        "repo": "facebookresearch/vggt",
        "category": "conference",
        "venue": "CVPR",
        "year": 2025,
        "award": "Best Paper Award",
        "title": "VGGT: Visual Geometry Grounded Transformer",
        "paper_url": "https://arxiv.org/abs/2503.11651",
    },
    {
        "repo": "facebookresearch/sam2",
        "category": "conference",
        "venue": "ICLR",
        "year": 2025,
        "award": "Spotlight",
        "title": "SAM 2: Segment Anything in Images and Videos",
        "paper_url": "https://arxiv.org/abs/2408.00714",
    },
    {
        "repo": "Tencent/HunyuanVideo",
        "category": "conference",
        "venue": "CVPR",
        "year": 2025,
        "award": None,
        "title": "HunyuanVideo: A Systematic Framework For Large Video Generative Models",
        "paper_url": "https://arxiv.org/abs/2412.03603",
    },
    {
        "repo": "THUDM/CogVideo",
        "category": "conference",
        "venue": "ICLR",
        "year": 2025,
        "award": None,
        "title": "CogVideoX: Text-to-Video Diffusion Models with An Expert Transformer",
        "paper_url": "https://arxiv.org/abs/2408.06072",
    },
    {
        "repo": "QwenLM/Qwen2.5-VL",
        "category": "conference",
        "venue": "CVPR",
        "year": 2025,
        "award": None,
        "title": "Qwen2.5-VL Technical Report: Dynamic Resolution ViT & Multimodal Rotary Position Embedding",
        "paper_url": "https://arxiv.org/abs/2502.13923",
    },
    {
        "repo": "HKUDS/MiniRAG",
        "category": "conference",
        "venue": "ACL",
        "year": 2025,
        "award": None,
        "title": "MiniRAG: Towards Extremely Simple Retrieval-Augmented Generation",
        "paper_url": "https://arxiv.org/abs/2501.06713",
    },
    {
        "repo": "HKUDS/AutoAgent",
        "category": "conference",
        "venue": "ACL",
        "year": 2025,
        "award": None,
        "title": "AutoAgent: A Fully-Automated and Zero-Code Framework for LLM Agents",
        "paper_url": "https://arxiv.org/abs/2502.05957",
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
    # ==================== Hall-of-Fame Classic Top Conferences ====================
    {
        "repo": "facebookresearch/mae",
        "category": "conference",
        "venue": "CVPR",
        "year": 2022,
        "award": "Oral",
        "title": "Masked Autoencoders Are Scalable Vision Learners (MAE)",
        "paper_url": "https://arxiv.org/abs/2111.06377",
    },
    {
        "repo": "facebookresearch/segment-anything",
        "category": "conference",
        "venue": "ICCV",
        "year": 2023,
        "award": "Best Paper Honorable",
        "title": "Segment Anything (SAM)",
        "paper_url": "https://arxiv.org/abs/2304.02643",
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
        "repo": "JingyunLiang/SwinIR",
        "category": "conference",
        "venue": "ICCV",
        "year": 2021,
        "award": "Best Paper",
        "title": "SwinIR: Image Restoration Using Swin Transformer",
        "paper_url": "https://arxiv.org/abs/2108.10257",
    },
    {
        "repo": "megvii-research/NAFNet",
        "category": "conference",
        "venue": "ECCV",
        "year": 2022,
        "award": None,
        "title": "Simple Baselines for Image Restoration (NAFNet)",
        "paper_url": "https://arxiv.org/abs/2204.04676",
    },
    {
        "repo": "IDEA-Research/GroundingDINO",
        "category": "conference",
        "venue": "ECCV",
        "year": 2024,
        "award": None,
        "title": "Grounding DINO: Marrying DINO with Grounded Pre-Training for Open-Set Object Detection",
        "paper_url": "https://arxiv.org/abs/2303.05499",
    },
    {
        "repo": "graphdeco-inria/gaussian-splatting",
        "category": "conference",
        "venue": "SIGGRAPH",
        "year": 2023,
        "award": "Best Paper",
        "title": "3D Gaussian Splatting for Real-Time Radiance Field Rendering",
        "paper_url": "https://arxiv.org/abs/2308.04079",
    },
    {
        "repo": "openai/CLIP",
        "category": "conference",
        "venue": "ICML",
        "year": 2021,
        "award": "Highly Cited",
        "title": "Learning Transferable Visual Models From Natural Language Supervision (CLIP)",
        "paper_url": "https://arxiv.org/abs/2103.00020",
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
        "repo": "microsoft/ClimaX",
        "category": "conference",
        "venue": "ICML",
        "year": 2023,
        "award": None,
        "title": "ClimaX: A foundation model for weather and climate",
        "paper_url": "https://arxiv.org/abs/2301.10343",
    },
    {
        "repo": "haotian-liu/LLaVA",
        "category": "conference",
        "venue": "NeurIPS",
        "year": 2023,
        "award": "Oral",
        "title": "Visual Instruction Tuning (LLaVA)",
        "paper_url": "https://arxiv.org/abs/2304.08485",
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
    {
        "repo": "yuqinie98/PatchTST",
        "category": "conference",
        "venue": "ICLR",
        "year": 2023,
        "award": None,
        "title": "A Time Series is Worth 64 Words: Long-term Forecasting with Transformers (PatchTST)",
        "paper_url": "https://arxiv.org/abs/2211.14730",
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
        "repo": "LiheYoung/Depth-Anything",
        "category": "conference",
        "venue": "CVPR",
        "year": 2024,
        "award": "Oral",
        "title": "Depth Anything: Unleashing the Power of Large-Scale Unlabeled Data",
        "paper_url": "https://arxiv.org/abs/2401.10891",
    },
]

# Clean, watermark-free official MCM/ICM O-Prize PDFs to find gorgeous flowcharts
CLEAN_OPRIZE_PDFS = [
    # 2024 ICM-E Official O-Prize + INFORMS Prize (Author's own compiled LaTeX PDF!)
    {
        "year": 2024,
        "prob": "E",
        "team": "2413552",
        "award": "O-Prize & INFORMS",
        "repo": "ydchen0806/24ICM_E_O_Award_Paper_code",
        "path": "ICM_E_2024_cyd.pdf",
    },
    # 2025 Official O-Prize native vector PDFs (zero WeChat watermarks!)
    {
        "year": 2025,
        "prob": "B",
        "team": "2501687",
        "award": "O-Prize",
        "repo": "Jackksonns/MCM-ICM-Outstanding-Papers",
        "path": "2025/B/2501687.pdf",
    },
    {
        "year": 2025,
        "prob": "D",
        "team": "2504188",
        "award": "O-Prize",
        "repo": "Jackksonns/MCM-ICM-Outstanding-Papers",
        "path": "2025/D/2504188.pdf",
    },
    {
        "year": 2025,
        "prob": "F",
        "team": "2504223",
        "award": "O-Prize",
        "repo": "Jackksonns/MCM-ICM-Outstanding-Papers",
        "path": "2025/F/2504223.pdf",
    },
    {
        "year": 2025,
        "prob": "A",
        "team": "2500836",
        "award": "O-Prize",
        "repo": "Jackksonns/MCM-ICM-Outstanding-Papers",
        "path": "2025/A/2500836.pdf",
    },
    # 2022 Official O-Prize PDFs from WinstonCHEN1/MCM_papers (check for clean vector diagrams)
    {
        "year": 2022,
        "prob": "C",
        "team": "2200688",
        "award": "O-Prize",
        "repo": "WinstonCHEN1/MCM_papers",
        "path": "2022/2200688.pdf",
    },
    {
        "year": 2022,
        "prob": "C",
        "team": "2203120",
        "award": "O-Prize",
        "repo": "WinstonCHEN1/MCM_papers",
        "path": "2022/2203120.pdf",
    },
]

SKIP_RE = re.compile(
    r"(shields\.io|badge|logo|banner|icon|star-history|colab|demo\.gif|\.mp4|\.webm|wechat|qr|sponsor|avatar|license)",
    re.IGNORECASE,
)
HINT_RE = re.compile(
    r"(teaser|motivation|overview|framework|architecture|pipeline|workflow|method|model|diagram|system|concept|fig1|fig_1|fig2|fig_2|main|structure|nafblock|sam|mae|clip|blip)",
    re.IGNORECASE,
)
MD_IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_IMG_RE = re.compile(r"<img\b[^>]*?\bsrc=[\"']([^\"']+)[\"'][^>]*>", re.IGNORECASE)


def _http_get(url: str, timeout: float = 35.0) -> bytes:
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


def _resolve_raw(src: str, owner: str, repo: str, branch: str) -> str:
    s = src.strip()
    if s.startswith("http://") or s.startswith("https://"):
        m = re.match(r"https?://github\.com/([^/]+)/([^/]+)/(?:blob|raw)/([^/]+)/(.+)", s)
        if m:
            o, r, br, rel = m.groups()
            return f"https://raw.githubusercontent.com/{o}/{r}/{br}/{rel.split('?')[0]}"
        return s
    rel = s.lstrip("./").split("?")[0]
    return urllib.parse.urljoin(f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/", rel)


def fetch_one_venue(spec: dict) -> dict:
    owner, repo = spec["repo"].split("/", 1)
    readme_text = ""
    used_branch = "main"
    lic_code, access_tier = "github-copyrighted", "restricted_preview"

    for br in ("main", "master"):
        for fn in ("README.md", "readme.md"):
            try:
                readme_text = _http_get(f"https://raw.githubusercontent.com/{owner}/{repo}/{br}/{fn}", 18.0).decode("utf-8", errors="ignore")
                if len(readme_text) > 50:
                    used_branch = br
                    break
            except Exception:  # noqa: BLE001
                continue
        if readme_text:
            break

    if not readme_text:
        # Try scraping rendered README image URLs from github.com repo page directly
        html = _http_get(f"https://github.com/{owner}/{repo}", 22.0).decode("utf-8", errors="ignore")
        readme_text = html

    for lic_fn in ("LICENSE", "LICENSE.txt", "LICENSE.md"):
        try:
            lic_txt = _http_get(f"https://raw.githubusercontent.com/{owner}/{repo}/{used_branch}/{lic_fn}", 10.0).decode("utf-8", errors="ignore")
            lic_code, access_tier = _detect_lic(lic_txt)
            break
        except Exception:  # noqa: BLE001
            continue

    urls: list[tuple[str, int]] = []
    seen: set[str] = set()
    for alt, link in MD_IMG_RE.findall(readme_text):
        if SKIP_RE.search(link) or link.lower().endswith(".gif"):
            continue
        u = _resolve_raw(link, owner, repo, used_branch)
        if u not in seen:
            seen.add(u)
            urls.append((u, 0 if HINT_RE.search(f"{alt} {link}") else 1))

    for link in HTML_IMG_RE.findall(readme_text):
        if SKIP_RE.search(link) or link.lower().endswith(".gif"):
            continue
        # Unwrap github camo or /raw/ links if needed
        u = _resolve_raw(link, owner, repo, used_branch)
        if "avatars.githubusercontent.com" in u or "github.githubassets.com" in u:
            continue
        if u not in seen:
            seen.add(u)
            urls.append((u, 0 if HINT_RE.search(link) else 1))

    urls.sort(key=lambda item: item[1])
    repo_dir = MEGA_DIR / "venues" / f"{owner}__{repo}"
    repo_dir.mkdir(parents=True, exist_ok=True)

    saved_files: list[str] = []
    for idx, (img_u, _) in enumerate(urls[:5]):
        if len(saved_files) >= 3:
            break
        try:
            data = _http_get(img_u, 30.0)
            if len(data) < 12000:
                continue
            # Quick magic-byte check for PNG / JPEG / WEBP
            if data[:8] == b"\x89PNG\r\n\x1a\n":
                ext = ".png"
            elif data[:3] == b"\xff\xd8\xff":
                ext = ".jpg"
            elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
                ext = ".webp"
            else:
                continue
            fp = repo_dir / f"cand_{idx + 1}{ext}"
            fp.write_bytes(data)
            saved_files.append(str(fp))
        except Exception:  # noqa: BLE001
            continue

    return {
        **spec,
        "github_url": f"https://github.com/{owner}/{repo}",
        "license_code": lic_code,
        "access_tier": access_tier,
        "saved_files": saved_files,
    }


def fetch_one_mcm_pdf(spec: dict) -> dict | None:
    mcm_dir = MEGA_DIR / "mcm_pdfs"
    mcm_dir.mkdir(parents=True, exist_ok=True)
    enc = "/".join(urllib.parse.quote(seg) for seg in spec["path"].split("/"))
    for br in ("main", "master"):
        raw_u = f"https://raw.githubusercontent.com/{spec['repo']}/{br}/{enc}"
        blob_u = f"https://github.com/{spec['repo']}/blob/{br}/{enc}"
        dst = mcm_dir / f"mcm_{spec['year']}_{spec['prob']}_{spec['team']}.pdf"
        try:
            if not dst.is_file():
                dst.write_bytes(_http_get(raw_u, 60.0))
            return {
                **spec,
                "paper_url": blob_u,
                "github_url": f"https://github.com/{spec['repo']}",
                "local_pdf": str(dst),
            }
        except Exception:  # noqa: BLE001
            continue
    return None


def main() -> None:
    MEGA_DIR.mkdir(parents=True, exist_ok=True)
    venue_results: list[dict] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futs = {pool.submit(fetch_one_venue, s): s["repo"] for s in MEGA_VENUES}
        for fut in concurrent.futures.as_completed(futs):
            repo_name = futs[fut]
            try:
                res = fut.result()
                venue_results.append(res)
                print(f"[VENUE] {repo_name}: {len(res['saved_files'])} image(s)")
            except Exception as exc:  # noqa: BLE001
                print(f"[VENUE ERR] {repo_name}: {exc}")

    mcm_results: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        futs_m = {pool.submit(fetch_one_mcm_pdf, s): s["team"] for s in CLEAN_OPRIZE_PDFS}
        for fut in concurrent.futures.as_completed(futs_m):
            team_id = futs_m[fut]
            try:
                res = fut.result()
                if res:
                    mcm_results.append(res)
                    print(f"[MCM PDF] #{team_id} ({res['year']}): OK")
            except Exception as exc:  # noqa: BLE001
                print(f"[MCM ERR] #{team_id}: {exc}")

    (MEGA_DIR / "mega_manifest.json").write_text(
        json.dumps({"venues": venue_results, "mcm_pdfs": mcm_results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\nMega fetch complete! Venues={len(venue_results)}, MCM_PDFs={len(mcm_results)}")


if __name__ == "__main__":
    main()
