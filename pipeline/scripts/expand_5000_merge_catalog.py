from __future__ import annotations

import concurrent.futures
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))
sys.path.insert(0, str(ROOT_DIR / "pipeline" / "scripts"))

from figpipe.processors.image_resizer import create_tiered_derivatives  # noqa: E402
from figpipe.processors.palette import extract_palette_and_family  # noqa: E402

from expand_5000_common import (  # noqa: E402
    CACHE_DIR,
    CATALOG_PATH,
    EXISTING_INDEX_PATH,
    DedupRegistry,
    det_uuid,
    extract_openreview_id,
)

OUT_IMG_DIR = ROOT_DIR / "web" / "public" / "seed" / "curated_v2"
OUT_IMG_DIR.mkdir(parents=True, exist_ok=True)
REPORT_PATH = CACHE_DIR / "curation_report.json"

TARGET_TOTAL = 5000

MODULE_RE = re.compile(
    r"\b(attention|adapter|lora|peft|token|kernel|gate|gating|routing|router|moe|block|layer|"
    r"quantiz\w*|prun\w*|head|normalization|pooling|patch\w*|positional|embedding|perceiver|mamba|ssm|operator|module|cell)\b",
    re.IGNORECASE,
)
FLOW_RE = re.compile(
    r"\b(pipeline|workflow|flowchart|multi-agent|agentic|step-by-step|chain|tree|search|planning|"
    r"synthesis|curation|retrieval|rag|protocol|procedure|stages?|pathway|sankey|chord)\b",
    re.IGNORECASE,
)
ARCH_RE = re.compile(
    r"\b(architecture|framework|network|transformer|backbone|u-?net|autoencoder|encoder-decoder|diffusion|system|overview|model)\b",
    re.IGNORECASE,
)
COMPARE_RE = re.compile(
    r"\b(vs\.?|versus|contrast\w*|dual[- ]|bi[- ]|bidirectional|two-stage|twin|bridg\w*|disentangl\w*|decoupl\w*|compar\w*)\b",
    re.IGNORECASE,
)
CYCLIC_RE = re.compile(
    r"\b(iterat\w*|loop\w*|cycle|cyclic|recurrent|self-play|self-improv\w*|evolv\w*|evolution\w*|feedback|continual|refin\w*|test-time|reinforc\w*)\b",
    re.IGNORECASE,
)
RADIAL_RE = re.compile(
    r"\b(holistic|omni\w*|survey|arena|world|ecosystem|taxonomy|atlas|universal|comprehensive|chord|network|hub)\b",
    re.IGNORECASE,
)
MOTIV_RE = re.compile(
    r"\b(motivation|teaser|challenge|problem|concept\w*|schematic|mechanism|illustration|intuition|paradigm)\b",
    re.IGNORECASE,
)

DOMAIN_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("Multimodal / VLM", re.compile(r"\b(multimodal|vision-language|vlm|mllm|clip|image-text|video-text|cross-modal)\b", re.I)),
    ("LLM & Reasoning", re.compile(r"\b(llm\w*|language model\w*|reasoning|chain-of-thought|prompt\w*|alignment|rlhf|dpo|decoding|token)\b", re.I)),
    ("Agent & Planning", re.compile(r"\b(agent\w*|tool\w*|planning|autonomous|gui|environment|world model)\b", re.I)),
    ("Diffusion & Generation", re.compile(r"\b(diffusion|generat\w*|text-to-image|text-to-video|3d|gaussian splatting|nerf|flow matching)\b", re.I)),
    ("Robotics & Embodied AI", re.compile(r"\b(robot\w*|embodied|manipulation|locomotion|navigation|visuomotor|policy|reinforcement learning)\b", re.I)),
    ("Graph & Science", re.compile(r"\b(graph|gnn|molecul\w*|protein|drug|single-cell|medical|clinical|weather|physics|pde|quantum|climate|ecology|geoscience)\b", re.I)),
    ("Time-Series & Tabular", re.compile(r"\b(time[- ]series|forecasting|temporal|spatio-temporal|tabular)\b", re.I)),
    ("CV & Representation", re.compile(r"\b(segmentation|detection|restoration|depth|self-supervised|contrastive|vision transformer|vit|microscopy)\b", re.I)),
    ("Climate & Earth Science", re.compile(r"\b(climate|carbon|drought|warming|ocean|forest|ecosystem|biodiversity|hydrolog\w*|soil|atmosphere|crop|food)\b", re.I)),
]


def _detect_grid_gutters(gray_small: np.ndarray) -> tuple[bool, bool]:
    h, w = gray_small.shape
    if h < 40 or w < 40:
        return False, False
    inner = gray_small[int(h * 0.12) : int(h * 0.88), int(w * 0.12) : int(w * 0.88)]
    row_white = np.mean(inner > 245, axis=1)
    col_white = np.mean(inner > 245, axis=0)
    return bool(np.any(row_white > 0.96)), bool(np.any(col_white > 0.96))


def _infer_domains(item: dict) -> list[str]:
    if item.get("domains"):
        return list(item["domains"])[:3]
    text = " ".join([
        str(item.get("paper_title") or ""),
        str(item.get("caption") or ""),
        str(item.get("areas") or ""),
        " ".join(item.get("keywords") or []),
        str(item.get("venue") or ""),
    ])
    matched = [name for name, pat in DOMAIN_RULES if pat.search(text)]
    if not matched:
        if item["source_category"] == "journal" and item["venue"] != "TMLR":
            matched = ["Natural Sciences"]
        else:
            matched = ["Machine Learning"]
    return matched[:3]


def _infer_figure_type(item: dict) -> str:
    if item["source_channel"] == "chutj_sci_gallery":
        prim = item.get("primary_category", "")
        if prim in ("Flowcharts & research frameworks", "Sankey & chord diagrams"):
            return "flowchart"
        if prim in ("Paths & networks",):
            return "architecture"
        return "motivation"

    text = f"{item.get('paper_title', '')} {item.get('caption', '')}"
    if FLOW_RE.search(text) and not ARCH_RE.search(text):
        return "flowchart"
    if MODULE_RE.search(text) and ("module" in text.lower() or "block" in text.lower() or "attention" in text.lower()):
        return "module"
    if ARCH_RE.search(text):
        return "architecture"
    if FLOW_RE.search(text):
        return "flowchart"
    if MOTIV_RE.search(text):
        return "motivation"
    return "architecture"


def _infer_topology(item: dict, w: int, h: int, has_h: bool, has_v: bool) -> str:
    text = f"{item.get('paper_title', '')} {item.get('caption', '')}"
    aspect = w / max(1, h)
    if COMPARE_RE.search(text):
        return "dual_branch_compare"
    if CYCLIC_RE.search(text):
        return "cyclic_iterative"
    if RADIAL_RE.search(text) and 0.72 <= aspect <= 2.25:
        return "center_radial"
    if item["source_channel"] == "chutj_sci_gallery" and "Multi-panel layouts" in (item.get("categories") or []):
        return "multi_panel_grid"
    if has_h and has_v and 1.10 <= aspect <= 2.40:
        return "multi_panel_grid"
    if aspect >= 1.90 or (aspect >= 1.55 and not has_h):
        return "left_to_right"
    if aspect <= 1.28 or (has_h and not has_v and aspect < 1.75):
        return "top_to_bottom"
    return "left_to_right"


def _infer_visual_styles(fig_type: str, item: dict, family: str) -> list[str]:
    styles = ["flat_card"]
    if item["source_channel"] == "chutj_sci_gallery":
        styles.append("icon_rich")
        if item.get("primary_category") == "Maps":
            styles.append("real_sample_embedded")
        else:
            styles.append("minimal_line")
    elif fig_type in ("architecture", "module"):
        styles.append("tensor_math")
        styles.append("minimal_line")
    elif fig_type == "motivation":
        styles.append("icon_rich")
        styles.append("real_sample_embedded")
    else:
        styles.append("minimal_line")
    if family == "monochrome" and "minimal_line" not in styles:
        styles.append("minimal_line")
    return list(dict.fromkeys(styles))[:3]


def _map_quality_score(item: dict) -> int:
    vs = float(item.get("visual_score") or 75.0)
    ch = item["source_channel"]
    if ch == "chutj_sci_gallery":
        if item["venue"] in ("Nature", "Science") or vs >= 84.0:
            return 10
        return 9
    if ch == "paperbanana_bench":
        return 10 if vs >= 84.0 else 9
    if ch == "figurebench":
        if item.get("award_or_track") or item["source_category"] == "journal" or vs >= 90.0:
            return 10
        return 9 if vs >= 78.0 else 8
    # diagrambank (Oral / Notable Top-5% / TMLR / Spotlight)
    awd = str(item.get("award_or_track") or "")
    if ("Oral" in awd or "Top-5" in awd) and vs >= 90.0:
        return 10
    if "Oral" in awd or "Top-5" in awd or item["venue"] == "TMLR":
        return 9
    return 8 if vs < 86.0 else 9


def _build_takeaways(item: dict, fig_type: str, topo: str) -> list[str]:
    topo_tips = {
        "left_to_right": "采用通栏左→右横向视觉流，适合置于论文双栏顶部（LaTeX figure*），模块层级与数据流向清晰对齐。",
        "top_to_bottom": "采用上→下分层递进构图，将输入背景置于上方、核心机理或架构细化置于中下层，符合审稿人阅读视线。",
        "dual_branch_compare": "采用双路/正反对比构图，直观并置传统范式与本文创新机制，快速突出核心方法差异。",
        "center_radial": "采用中心统摄/辐射式构图，围绕核心模型或关键机制展开多维关联，视觉平衡感强。",
        "cyclic_iterative": "采用闭环迭代/反馈增强构图，清晰表达多轮优化、智能体协同或循环演化路径。",
        "multi_panel_grid": "采用多子图模块化拼合构图（(a)(b)(c) 分区联动），兼顾宏观机理引入与局部细节刻画。",
    }
    tips: list[str] = []
    badge = f"（{item['award_or_track']}）" if item.get("award_or_track") else ""
    if item["source_channel"] == "chutj_sci_gallery":
        tips.append(f"{item['venue']} {item['venue_year']} 顶刊严选{badge}：{topo_tips.get(topo, topo_tips['multi_panel_grid'])}")
        for note in (item.get("notes") or [])[:1]:
            clean_note = re.sub(r"\s+", " ", note).strip()
            tips.append(f"原图设计拆解：{clean_note[:220]}")
    elif item["source_channel"] == "paperbanana_bench":
        tips.append(f"NeurIPS 2025 PaperBanana 方法图金标准：{topo_tips.get(topo, topo_tips['left_to_right'])}")
        tips.append("经学术绘图基准人工审核的高清晰度方法架构图，适合直接借鉴其模块封装、箭头层级与留白节奏。")
    elif item["source_channel"] == "figurebench":
        tips.append(f"{item['venue']} {item['venue_year']}{badge} 核心方法主图（FigureBench 严选）：{topo_tips.get(topo, topo_tips['left_to_right'])}")
        tips.append("源自论文核心方法主图高清矢量导出，配色经 CIE LAB 聚类提炼为底部 5 色色卡，支持一键导出至 LaTeX / Matplotlib / PPT。")
    else:
        tips.append(f"{item['venue']} {item['venue_year']}{badge} 三模型认证架构图：{topo_tips.get(topo, topo_tips['left_to_right'])}")
        tips.append("配色已通过 CIE LAB 感知空间提炼为底部 5 色比例色卡，可直接一键复制为 LaTeX / Matplotlib / PPT 主题色。")
    return tips[:3]


def _process_one(args: tuple[int, dict]) -> dict | None:
    idx, item = args
    src_path = Path(item["src_path"])
    if not src_path.exists():
        return None

    stem = f"v2_{idx:04d}_{det_uuid(item['external_id'])[:8]}"
    access_tier = item["access_tier"]
    thumb_path, hd_path, orig_w, orig_h = create_tiered_derivatives(
        src_image=src_path,
        out_dir=OUT_IMG_DIR,
        file_stem=stem,
        access_tier=access_tier,
        thumb_max_width=640,
        hd_max_width=2200,
    )
    swatches, family = extract_palette_and_family(src_path, top_k=5)
    with Image.open(src_path) as im:
        g = im.convert("L")
        g.thumbnail((240, 240), Image.Resampling.BILINEAR)
        has_h, has_v = _detect_grid_gutters(np.asarray(g))

    fig_type = _infer_figure_type(item)
    topo = _infer_topology(item, orig_w, orig_h, has_h, has_v)
    styles = _infer_visual_styles(fig_type, item, family)
    domains = _infer_domains(item)
    q_score = _map_quality_score(item)

    role_zh = {
        "motivation": "机理与概念主图",
        "architecture": "系统总框架与架构图",
        "flowchart": "多阶段流程与技术路线图",
        "module": "核心子模块结构细节图",
    }[fig_type]
    badge_prefix = f"{item['award_or_track']} · " if item.get("award_or_track") else ""
    summary_zh = f"{item['venue']} {item['venue_year']} {badge_prefix}{role_zh}：《{item['paper_title']}》"
    summary_en = f"{item['venue']} {item['venue_year']} ({fig_type}): {item['paper_title']}"

    # Timestamp slightly newer or nicely interleaved for sorting
    year = int(item["venue_year"])
    month = {2026: 11, 2025: 9, 2024: 7, 2023: 5}.get(year, 6)
    day = min(28, max(1, 1 + (idx % 28)))
    hour = (idx // 28) % 24
    minute = idx % 60
    created_at = f"2026-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:00Z"

    return {
        "id": det_uuid(f"fig:{item['external_id']}"),
        "paper_id": det_uuid(f"paper:{item['external_id']}"),
        "figure_label": item["figure_label"],
        "figure_type": fig_type,
        "layout_topology": topo,
        "visual_styles": styles,
        "color_palette": [s.to_dict() for s in swatches],
        "color_family": family,
        "thumb_url": f"/seed/curated_v2/{thumb_path.name}",
        "hd_url": f"/seed/curated_v2/{hd_path.name}" if hd_path is not None else None,
        "width": orig_w,
        "height": orig_h,
        "caption": item["caption"],
        "summary_zh": summary_zh,
        "summary_en": summary_en,
        "design_takeaways": _build_takeaways(item, fig_type, topo),
        "quality_score": q_score,
        "source_category": item["source_category"],
        "venue": item["venue"],
        "venue_year": year,
        "award_or_track": item.get("award_or_track"),
        "paper_title": item["paper_title"],
        "paper_authors": item.get("paper_authors") or [],
        "external_id": item["external_id"],
        "paper_url": item["paper_url"],
        "github_url": item.get("github_url"),
        "license_code": item["license_code"],
        "access_tier": access_tier,
        "domains": domains,
        "created_at": created_at,
    }


def main() -> None:
    t0 = time.time()
    raw_catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    # Preserve original 3,512 base catalog (idempotent on re-run)
    # Strict major-venue policy: drop any journal/conference venue with < 100 figures;
    # focus expansion exclusively on the 7 major >=100 conferences (+ keep math_modeling intact)
    MAJOR_VENUES = {"NeurIPS", "ICLR", "ICML", "CVPR", "ACL", "AAAI", "ICCV"}

    # Always restore from clean 3,512 backup so re-runs are 100% deterministic
    backup_path = CACHE_DIR / "catalog_backup_3512.json"
    source_base = json.loads((backup_path if backup_path.exists() else CATALOG_PATH).read_text(encoding="utf-8"))
    base_catalog = [
        it for it in source_base
        if not str(it.get("external_id", "")).startswith(("chutj:", "paperbanana:", "diagrambank:", "figurebench:"))
        and (it.get("source_category") == "math_modeling" or it.get("venue") in MAJOR_VENUES)
    ]
    dropped_base = len(source_base) - len(base_catalog)
    need = TARGET_TOTAL - len(base_catalog)
    print(f"Base catalog (after dropping {dropped_base} sparse <100 venue items): {len(base_catalog)} | Need net new: {need}", flush=True)
    if need <= 0:
        print("Already at or above target!")
        return

    reg = DedupRegistry.from_index_file(EXISTING_INDEX_PATH)

    # Load curated major-venue pools ONLY (NeurIPS / ICLR / ICML / CVPR / ACL / AAAI / ICCV)
    pb_all = [x for x in json.loads((CACHE_DIR / "paperbanana_selected.json").read_text(encoding="utf-8")) if x.get("venue") in MAJOR_VENUES]
    fb_path = CACHE_DIR / "figurebench_selected.json"
    fb_major = [x for x in (json.loads(fb_path.read_text(encoding="utf-8")) if fb_path.exists() else []) if x.get("venue") in MAJOR_VENUES]
    db_path = CACHE_DIR / "diagrambank_selected.json"
    db_major = [x for x in (json.loads(db_path.read_text(encoding="utf-8")) if db_path.exists() else []) if x.get("venue") in MAJOR_VENUES]
    boost_path = CACHE_DIR / "diagrambank_boost_major.json"
    db_boost = [x for x in (json.loads(boost_path.read_text(encoding="utf-8")) if boost_path.exists() else []) if x.get("venue") in MAJOR_VENUES]

    fb_major.sort(key=lambda x: (x.get("priority", 0), x.get("visual_score", 0)), reverse=True)
    pb_all.sort(key=lambda x: x.get("visual_score", 0), reverse=True)
    db_all_major = db_major + db_boost
    db_all_major.sort(key=lambda x: x.get("visual_score", 0), reverse=True)

    print(
        f"Available major-venue pools before final cross-channel dedup: "
        f"FigureBench_Major={len(fb_major)}, PaperBanana={len(pb_all)}, DiagramBank_Oral_Spotlight={len(db_all_major)}",
        flush=True,
    )

    ordered_pools = [
        ("figurebench_major", fb_major, len(fb_major)),
        ("paperbanana_neurips", pb_all, len(pb_all)),
        ("diagrambank_oral_spotlight", db_all_major, need),
    ]

    chosen: list[dict] = []
    dedup_stats = Counter()
    channel_counts = Counter()

    for pool_name, pool, cap in ordered_pools:
        taken_here = 0
        for item in pool:
            if len(chosen) >= need or taken_here >= cap:
                break
            ext_id = item["external_id"]
            title = item.get("paper_title")
            doi = item.get("doi")
            or_id = extract_openreview_id(item.get("paper_url"))

            # For Chutj journals we allow up to 2 distinct schematics from same DOI (already capped in chutj script),
            # so check external_id + visual hash; for conferences strictly 1 per paper title/OpenReview ID.
            if pool_name != "chutj_journals":
                mdup = reg.is_metadata_dup(title=title, doi=doi, openreview_id=or_id, external_id=ext_id)
                if mdup:
                    dedup_stats[f"{pool_name}:{mdup}"] += 1
                    continue
            else:
                if ext_id in reg.external_ids:
                    dedup_stats[f"{pool_name}:dup_external_id"] += 1
                    continue

            vdup = reg.is_visual_dup(item["sha256"], int(item["dhash"]), int(item["phash"]), threshold=6)
            if vdup:
                dedup_stats[f"{pool_name}:{vdup}"] += 1
                continue

            reg.register(
                title=title if pool_name != "chutj_journals" else None,
                doi=doi if pool_name != "chutj_journals" else None,
                openreview_id=or_id,
                external_id=ext_id,
                sha256=item["sha256"],
                dhash=int(item["dhash"]),
                phash=int(item["phash"]),
            )
            chosen.append(item)
            taken_here += 1
            channel_counts[pool_name] += 1

    print(f"\nFinal chosen new figures: {len(chosen)} / {need} | by channel: {dict(channel_counts)}", flush=True)
    assert len(chosen) == need, f"Expected {need} new figures, only got {len(chosen)}!"
    print(f"Cross-channel dedup skipped: {dict(dedup_stats)}", flush=True)

    # Clean old curated_v2 files before writing fresh deterministic set
    for old_f in OUT_IMG_DIR.glob("*.webp"):
        old_f.unlink(missing_ok=True)

    # Build WebP derivatives + CIE LAB palettes across all CPU cores
    workers = min(12, max(2, os.cpu_count() or 4))
    new_records: list[dict] = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
        for done_i, rec in enumerate(ex.map(_process_one, list(enumerate(chosen)), chunksize=16), start=1):
            if rec is not None:
                new_records.append(rec)
            if done_i % 250 == 0 or done_i == len(chosen):
                print(f"  Built derivatives & palettes: {done_i}/{len(chosen)} ({time.time() - t0:.1f}s)", flush=True)

    # Keep hand-curated 68 entries at front, then interleave/sort rest by quality & year
    hand_curated = [it for it in base_catalog if not str(it.get("external_id", "")).startswith("topconf:")]
    topconf_base = [it for it in base_catalog if str(it.get("external_id", "")).startswith("topconf:")]

    # Put new top-journal items prominently right after hand-curated, then sort remaining conference/journal items
    new_journals = [it for it in new_records if it["source_category"] == "journal"]
    new_confs = [it for it in new_records if it["source_category"] != "journal"]
    rest = new_confs + topconf_base
    rest.sort(key=lambda x: (x["quality_score"], x["venue_year"], x["created_at"]), reverse=True)
    new_journals.sort(key=lambda x: (x["quality_score"], x["venue_year"], x["created_at"]), reverse=True)

    final_catalog = hand_curated + new_journals + rest

    # Backup original catalog once
    backup_path = CACHE_DIR / "catalog_backup_3512.json"
    if not backup_path.exists():
        backup_path.write_bytes(CATALOG_PATH.read_bytes())

    CATALOG_PATH.write_text(
        json.dumps(final_catalog, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    report = {
        "base_count": len(base_catalog),
        "added_count": len(new_records),
        "final_total": len(final_catalog),
        "added_by_channel": dict(channel_counts),
        "dedup_skipped": dict(dedup_stats),
        "final_by_category": dict(Counter(x["source_category"] for x in final_catalog)),
        "final_by_figure_type": dict(Counter(x["figure_type"] for x in final_catalog)),
        "final_by_venue_top25": Counter(x["venue"] for x in final_catalog).most_common(25),
        "final_by_year": sorted(Counter(x["venue_year"] for x in final_catalog).items(), reverse=True),
        "final_by_access_tier": dict(Counter(x["access_tier"] for x in final_catalog)),
        "catalog_size_mb": round(CATALOG_PATH.stat().st_size / (1024 * 1024), 2),
        "elapsed_sec": round(time.time() - t0, 1),
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n=== MERGE COMPLETE ===")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
