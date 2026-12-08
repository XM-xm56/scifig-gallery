from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_raw_downloads"
UA = {"User-Agent": "SciFigGalleryIngestor/0.1"}

MCM_PDF_TARGETS = [
    # 2022 O-Prize
    {"year": 2022, "prob": "C", "team": "2200401", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2022/C/2200401.pdf"},
    {"year": 2022, "prob": "E", "team": "2202171", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2022/E/2202171.pdf"},
    {"year": 2022, "prob": "A", "team": "2200289", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2022/A/2200289.pdf"},
    # 2023 O-Prize
    {"year": 2023, "prob": "C", "team": "2300348", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2023/C/2300348.pdf"},
    {"year": 2023, "prob": "E", "team": "2301428", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2023/E/2301428.pdf"},
    # 2024 O-Prize
    {"year": 2024, "prob": "C", "team": "2401298", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2024/C/2401298.pdf"},
    {"year": 2024, "prob": "A", "team": "2400996", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2024/A/2400996.pdf"},
    # 2025 O-Prize
    {"year": 2025, "prob": "E", "team": "2508861", "repo": "Catcat-Lee/Outstanding-Winner-Paper-for-Problem-E-at-ICM-2025", "path": "2508861 (Compressed version).pdf"},
    {"year": 2025, "prob": "C", "team": "2500759", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2025/C/2500759.pdf"},
    # 2026 MCM full paper PDF (#2600492)
    {"year": 2026, "prob": "A", "team": "2600492", "repo": "RamessesN/MCM2026-Eve_Of_Artemis", "path": "paper/2600492.pdf"},
]

DIRECT_ASSETS = [
    # 2024 ICM-E O-Prize + INFORMS Prize author original LaTeX figures
    {
        "year": 2024,
        "label": "2024_ICM_E_2413552_teasor",
        "repo": "ydchen0806/24ICM_E_O_Award_Paper_code",
        "path": "paper_source_24/figure/teasor.png",
        "paper_url": "https://github.com/ydchen0806/24ICM_E_O_Award_Paper_code/blob/main/2413552.pdf",
    },
    {
        "year": 2024,
        "label": "2024_ICM_E_2413552_teasor2",
        "repo": "ydchen0806/24ICM_E_O_Award_Paper_code",
        "path": "paper_source_24/figure/teasor2.png",
        "paper_url": "https://github.com/ydchen0806/24ICM_E_O_Award_Paper_code/blob/main/2413552.pdf",
    },
    # 2026 MCM C O-Prize repo images
    {
        "year": 2026,
        "label": "2026_MCM_C_oprize_img1",
        "repo": "lnlll162/2026_mcm_c_o_prize",
        "path": "image.png",
        "paper_url": "https://github.com/lnlll162/2026_mcm_c_o_prize",
    },
    {
        "year": 2026,
        "label": "2026_MCM_C_oprize_img2",
        "repo": "lnlll162/2026_mcm_c_o_prize",
        "path": "image copy.png",
        "paper_url": "https://github.com/lnlll162/2026_mcm_c_o_prize",
    },
    {
        "year": 2026,
        "label": "2026_MCM_C_oprize_img3",
        "repo": "lnlll162/2026_mcm_c_o_prize",
        "path": "image copy 2.png",
        "paper_url": "https://github.com/lnlll162/2026_mcm_c_o_prize",
    },
    {
        "year": 2026,
        "label": "2026_MCM_2600492_model",
        "repo": "RamessesN/MCM2026-Eve_Of_Artemis",
        "path": "paper/figures/model.png",
        "paper_url": "https://github.com/RamessesN/MCM2026-Eve_Of_Artemis/blob/main/paper/2600492.pdf",
    },
    # ICML 2024 InternLM-XComposer2 README check & NeurIPS 2022 FlashAttention banner
    {
        "year": 2022,
        "label": "neurips22_flashattention",
        "repo": "Dao-AILab/flash-attention",
        "path": "assets/flashattn_banner.jpg",
        "paper_url": "https://arxiv.org/abs/2205.14135",
    },
]


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA, method="GET")
    with urllib.request.urlopen(req, timeout=60.0) as r:  # noqa: S310
        return r.read()


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    downloaded: dict[str, list[dict]] = {"pdfs": [], "images": []}

    for item in DIRECT_ASSETS:
        enc = "/".join(urllib.parse.quote(seg) for seg in item["path"].split("/"))
        url = f"https://raw.githubusercontent.com/{item['repo']}/main/{enc}"
        ext = Path(item["path"]).suffix or ".png"
        dst = RAW_DIR / f"{item['label']}{ext}"
        try:
            if not dst.is_file():
                dst.write_bytes(_get(url))
            print(f"[IMG OK] {dst.name} ({dst.stat().st_size // 1024} KB)")
            downloaded["images"].append({**item, "local_path": str(dst)})
        except Exception as exc:  # noqa: BLE001
            print(f"[IMG WARN] {item['label']}: {exc}")

    for spec in MCM_PDF_TARGETS:
        enc = "/".join(urllib.parse.quote(seg) for seg in spec["path"].split("/"))
        url = f"https://raw.githubusercontent.com/{spec['repo']}/main/{enc}"
        blob_url = f"https://github.com/{spec['repo']}/blob/main/{enc}"
        dst = RAW_DIR / f"mcm_{spec['year']}_{spec['prob']}_{spec['team']}.pdf"
        try:
            if not dst.is_file():
                dst.write_bytes(_get(url))
            print(f"[PDF OK] {dst.name} ({dst.stat().st_size // 1024} KB)")
            downloaded["pdfs"].append({**spec, "paper_url": blob_url, "local_path": str(dst)})
        except Exception as exc:  # noqa: BLE001
            print(f"[PDF WARN] {spec['team']}: {exc}")

    (RAW_DIR / "manifest.json").write_text(
        json.dumps(downloaded, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
