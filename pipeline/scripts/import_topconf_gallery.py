from __future__ import annotations

import concurrent.futures
import json
import os
import re
import sys
import time
import uuid
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

from figpipe.processors.palette import extract_palette_and_family  # noqa: E402

CATALOG_PATH = ROOT_DIR / "web" / "public" / "seed" / "catalog.json"
TOPCONF_META = ROOT_DIR / "pipeline" / ".cache" / "topconf_meta" / "data__figures.json"
TOPCONF_IMG_DIR = ROOT_DIR / "web" / "public" / "seed" / "topconf"
PALETTE_CACHE = ROOT_DIR / "pipeline" / ".cache" / "topconf_meta" / "palette_cache.json"

VENUE_MAP = {
    "iclr": "ICLR",
    "icml": "ICML",
    "neurips": "NeurIPS",
    "cvpr": "CVPR",
    "acl": "ACL",
    "aaai": "AAAI",
}

PATTERN_ZH = {
    "teaser": "开篇主视觉与核心贡献概览（Teaser）",
    "conceptual": "核心机理与视觉隐喻概念图（Conceptual）",
    "framework": "多模块协同系统总框架图（Framework）",
    "pipeline": "端到端多阶段处理流水线图（Pipeline）",
    "architecture": "神经网络内部层级与张量连接架构图（Architecture）",
    "taxonomy": "研究领域任务/基准分类全景图（Taxonomy）",
    "comparison": "方法范式与算子结构正反对比图（Comparison）",
    "results": "方法架构与多维评测综合概览图（Overview）",
}

MODULE_RE = re.compile(
    r"\b(attention|adapter|lora|peft|token|kernel|gate|gating|routing|router|moe|block|layer|"
    r"quantiz\w*|prun\w*|head|normalization|pooling|patch\w*|positional|embedding|perceiver|mamba|ssm|operator)\b",
    re.IGNORECASE,
)
FLOW_RE = re.compile(
    r"\b(pipeline|workflow|multi-agent|agentic|agents|step-by-step|chain|tree|search|planning|"
    r"benchmark\w*|evaluation|curation|synthesis|data-centric|retrieval|rag)\b",
    re.IGNORECASE,
)
ARCH_RE = re.compile(
    r"\b(architecture|network|transformer|backbone|u-net|unet|autoencoder|encoder-decoder|diffusion)\b",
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
    r"\b(holistic|omni\w*|survey|arena|world|ecosystem|taxonomy|atlas|360|universal|all-in-one|comprehensive)\b",
    re.IGNORECASE,
)

DOMAIN_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("Multimodal / VLM", re.compile(r"\b(multimodal|vision-language|vlm|mllm|clip|visual-linguistic|image-text|video-text)\b", re.I)),
    ("LLM & Reasoning", re.compile(r"\b(llm\w*|language model\w*|reasoning|chain-of-thought|prompt\w*|instruction|alignment|rlhf|dpo)\b", re.I)),
    ("Agent & Planning", re.compile(r"\b(agent\w*|tool\w*|planning|autonomous|web|gui|environment)\b", re.I)),
    ("Diffusion & Generation", re.compile(r"\b(diffusion|generat\w*|text-to-image|text-to-video|3d|gaussian splatting|nerf|flow matching)\b", re.I)),
    ("Robotics & Embodied AI", re.compile(r"\b(robot\w*|embodied|manipulation|locomotion|navigation|visuomotor|policy)\b", re.I)),
    ("Graph & Science", re.compile(r"\b(graph|gnn|molecul\w*|protein|drug|single-cell|medical|clinical|weather|physics|pde)\b", re.I)),
    ("Time-Series & Tabular", re.compile(r"\b(time[- ]series|forecasting|temporal|spatio-temporal|tabular)\b", re.I)),
    ("CV & Representation", re.compile(r"\b(segmentation|detection|restoration|depth|self-supervised|contrastive|vision transformer|vit)\b", re.I)),
]


def _det_uuid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"scifig-topconf:{key}"))


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def _infer_domains(title: str, venue: str) -> list[str]:
    matched = [name for name, pat in DOMAIN_RULES if pat.search(title)]
    if not matched:
        if venue == "acl":
            matched = ["NLP"]
        elif venue == "cvpr":
            matched = ["CV"]
        else:
            matched = ["Machine Learning"]
    return matched[:3]


def _map_figure_type(pattern: str, title: str) -> str:
    if pattern in ("architecture", "comparison", "results") and MODULE_RE.search(title):
        return "module"
    if pattern in ("pipeline", "taxonomy"):
        return "flowchart"
    if pattern == "framework":
        return "flowchart" if FLOW_RE.search(title) else "architecture"
    if pattern in ("architecture", "results"):
        return "architecture"
    # teaser / conceptual / comparison
    if pattern == "teaser":
        if FLOW_RE.search(title) and not ARCH_RE.search(title):
            return "flowchart"
        if MODULE_RE.search(title) and "attention" in title.lower():
            return "module"
    return "motivation"


def _detect_grid_gutters(gray_small: np.ndarray) -> tuple[bool, bool]:
    """Fast projection check for full-width horizontal or full-height vertical white gutters."""
    # gray_small is ~ (H, W) in [0..255]
    h, w = gray_small.shape
    if h < 40 or w < 40:
        return False, False
    inner = gray_small[int(h * 0.12) : int(h * 0.88), int(w * 0.12) : int(w * 0.88)]
    row_white = np.mean(inner > 245, axis=1)
    col_white = np.mean(inner > 245, axis=0)
    has_h_gutter = bool(np.any(row_white > 0.96))
    has_v_gutter = bool(np.any(col_white > 0.96))
    return has_h_gutter, has_v_gutter


def _analyze_one_image(args: tuple[str, str]) -> tuple[str, dict]:
    fig_id, img_path_str = args
    img_path = Path(img_path_str)
    swatches, family = extract_palette_and_family(img_path, top_k=5)
    with Image.open(img_path) as im:
        g = im.convert("L")
        g.thumbnail((240, 240), Image.Resampling.BILINEAR)
        arr = np.array(g)
    has_h, has_v = _detect_grid_gutters(arr)
    return fig_id, {
        "palette": [{"hex": s.hex, "rgb": s.rgb, "ratio": round(s.ratio, 4)} for s in swatches],
        "family": family,
        "has_h": has_h,
        "has_v": has_v,
    }


def _map_topology(pattern: str, title: str, w: int, h: int, has_h: bool, has_v: bool) -> str:
    aspect = w / max(1, h)
    if pattern == "comparison" or COMPARE_RE.search(title):
        return "dual_branch_compare"
    if CYCLIC_RE.search(title):
        return "cyclic_iterative"
    if (pattern == "taxonomy" or RADIAL_RE.search(title)) and 0.72 <= aspect <= 2.25:
        return "center_radial"
    if has_h and has_v and 1.15 <= aspect <= 2.35:
        return "multi_panel_grid"
    if aspect >= 2.05 or (pattern in ("pipeline", "architecture", "framework") and aspect >= 1.65 and not has_h):
        return "left_to_right"
    if aspect <= 1.32 or (has_h and not has_v and aspect < 1.75):
        return "top_to_bottom"
    if pattern in ("teaser", "taxonomy"):
        return "multi_panel_grid"
    return "left_to_right"


def _map_visual_styles(pattern: str, aspect: float, family: str) -> list[str]:
    styles = ["flat_card"]
    if pattern in ("architecture", "results"):
        styles.append("tensor_math")
    elif pattern in ("teaser", "taxonomy"):
        styles.append("real_sample_embedded")
    elif pattern in ("conceptual", "comparison"):
        styles.append("icon_rich")
    else:
        styles.append("minimal_line")
    if family == "monochrome" and "minimal_line" not in styles:
        styles.append("minimal_line")
    return styles[:3]


def _map_quality_score(row: dict) -> int:
    raw = float(row.get("score") or 58.0)
    award = row.get("award")
    tier = row.get("tier")
    if award in ("best", "honorable"):
        return 10
    if tier == "oral" and raw >= 66.0:
        return 10
    if tier in ("oral", "spotlight") or raw >= 68.0:
        return 9
    if raw >= 57.5:
        return 8
    return 7


def _build_takeaways(venue_up: str, year: int, pattern: str, topo: str, award_str: str | None) -> list[str]:
    pat_desc = PATTERN_ZH.get(pattern, "顶会开篇主图")
    topo_tips = {
        "left_to_right": "采用通栏左→右横向视觉流，适合置于论文第 1~2 页顶部（LaTeX figure* 双栏环境），输入、核心模块与输出严格沿水平轴对齐。",
        "top_to_bottom": "采用上→下分层递进构图，将宏观概览或数据准备置于上层、方法细化置于下层，符合审稿人自上而下的自然阅读视线。",
        "dual_branch_compare": "采用双路/正反对比构图，直观并置『传统基线局限 vs. 本文创新机制』或双模态交互支路，3 秒立住论文核心贡献。",
        "center_radial": "采用中心统摄/全景辐射构图，围绕核心模型或评测基准展开多维任务与数据子集，信息密度高且极具视觉平衡感。",
        "cyclic_iterative": "采用闭环迭代/反馈增强构图，突出多轮演化、智能体交互或测试时自适应更新的数据回流路径。",
        "multi_panel_grid": "采用多子图模块化拼合构图（(a)(b)(c) 分区联动），兼顾宏观问题引入、方法流程与关键机理细化。",
    }
    badge = f"（{award_str}）" if award_str else ""
    return [
        f"{venue_up} {year}{badge}{pat_desc}代表范例：{topo_tips.get(topo, topo_tips['left_to_right'])}",
        "配色经 CIE LAB 聚类提炼为底部 5 色比例色卡，可直接一键复制为 Overleaf LaTeX \\definecolor、Matplotlib 或 PPT 主题色。",
    ]


def main() -> None:
    t0 = time.time()
    rows = json.loads(TOPCONF_META.read_text(encoding="utf-8"))
    existing_catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

    # Keep all our hand-curated entries (non-topconf-gallery) first
    curated_entries = [
        item for item in existing_catalog
        if not str(item.get("external_id", "")).startswith("topconf:")
    ]
    curated_norm_titles = {_norm_title(item["paper_title"]) for item in curated_entries}
    print(f"Preserving {len(curated_entries)} curated Journal / Conference / O-Prize entries.", flush=True)

    # Load or compute palette + gutter cache across all CPU cores
    cache: dict[str, dict] = {}
    if PALETTE_CACHE.exists():
        try:
            cache = json.loads(PALETTE_CACHE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cache = {}

    todo: list[tuple[str, str]] = []
    for r in rows:
        fid = r["id"]
        img_file = TOPCONF_IMG_DIR / r["venue"] / f"{fid}.jpg"
        if fid not in cache and img_file.exists():
            todo.append((fid, str(img_file)))

    print(f"Images needing CIE LAB palette & layout extraction: {len(todo)} / {len(rows)}", flush=True)
    if todo:
        workers = min(12, max(2, (os.cpu_count() or 4)))
        done_cnt = 0
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
            for fid, info in ex.map(_analyze_one_image, todo, chunksize=32):
                cache[fid] = info
                done_cnt += 1
                if done_cnt % 500 == 0:
                    print(f"  Extracted {done_cnt} / {len(todo)} palettes ({time.time() - t0:.1f}s)...", flush=True)
        PALETTE_CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        print(f"Saved palette cache ({len(cache)} items) in {time.time() - t0:.1f}s", flush=True)

    imported: list[dict] = []
    skipped_dup = 0
    for idx, r in enumerate(rows):
        fid = r["id"]
        title = r["title"].strip()
        if _norm_title(title) in curated_norm_titles:
            skipped_dup += 1
            continue

        venue_raw = r["venue"]
        venue_up = VENUE_MAP[venue_raw]
        year = int(r["year"])
        pattern = r["pattern"]
        w = int(r["w"])
        h = int(r["h"])
        info = cache.get(fid)
        if not info:
            continue

        award_or_track: str | None = None
        if r.get("award") == "best":
            award_or_track = "Best Paper"
        elif r.get("award") == "honorable":
            award_or_track = "Honorable Mention"
        elif r.get("tier") == "oral":
            award_or_track = "Oral"
        elif r.get("tier") == "spotlight":
            award_or_track = "Spotlight"

        fig_type = _map_figure_type(pattern, title)
        topo = _map_topology(pattern, title, w, h, bool(info["has_h"]), bool(info["has_v"]))
        family = info["family"]
        styles = _map_visual_styles(pattern, w / max(1, h), family)
        q_score = _map_quality_score(r)
        domains = _infer_domains(title, venue_raw)

        # Copyright tiering strictly following IMAGES_POLICY.md:
        # ICLR / ICML / NeurIPS / CVPR / ACL -> CC-BY-4.0 (open_hd); AAAI -> fair-use preview (restricted_preview)
        rel_img_url = f"/seed/topconf/{venue_raw}/{fid}.jpg"
        if venue_raw == "aaai":
            license_code = "AAAI-FairUse"
            access_tier = "restricted_preview"
            hd_url = None
        else:
            license_code = "CC-BY-4.0"
            access_tier = "open_hd"
            hd_url = rel_img_url

        authors = r.get("authors") or []
        if len(authors) > 8:
            authors = [*authors[:7], "et al."]

        badge_prefix = f"{award_or_track} · " if award_or_track else ""
        pat_short = PATTERN_ZH.get(pattern, "论文主图")
        summary_zh = f"{venue_up} {year} {badge_prefix}{pat_short}：《{title}》"
        summary_en = f"{venue_up} {year} ({pattern}): {title}"

        # Deterministic timestamp ordered by year & score so 'latest' and 'quality' sorts both feel crisp
        raw_score = float(r.get("score") or 58.0)
        sec = min(59, max(0, int(raw_score) % 60))
        minute = min(59, idx % 60)
        hour = min(23, (idx // 60) % 24)
        day = min(28, max(1, 1 + (idx // 1440)))
        month = {2026: 10, 2025: 8, 2024: 6, 2023: 4}.get(year, 5)
        created_at = f"2026-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:{sec:02d}Z"

        imported.append({
            "id": _det_uuid(f"fig:{fid}"),
            "paper_id": _det_uuid(f"paper:{fid}"),
            "figure_label": f"Figure 1 ({pattern.capitalize()})",
            "figure_type": fig_type,
            "layout_topology": topo,
            "visual_styles": styles,
            "color_palette": info["palette"],
            "color_family": family,
            "thumb_url": rel_img_url,
            "hd_url": hd_url,
            "width": w,
            "height": h,
            "caption": f"Figure 1 ({venue_up} {year}): {title}",
            "summary_zh": summary_zh,
            "summary_en": summary_en,
            "design_takeaways": _build_takeaways(venue_up, year, pattern, topo, award_or_track),
            "quality_score": q_score,
            "source_category": "conference",
            "venue": venue_up,
            "venue_year": year,
            "award_or_track": award_or_track,
            "paper_title": title,
            "paper_authors": authors,
            "external_id": f"topconf:{fid}",
            "paper_url": r["paper"],
            "github_url": "https://github.com/qwdwqfwq/topconf-paper-figure-gallery",
            "license_code": license_code,
            "access_tier": access_tier,
            "domains": domains,
            "created_at": created_at,
        })

    # Combine curated entries (given 2026-11 timestamps so they stay prominent) + imported topconf entries
    imported.sort(key=lambda x: (x["quality_score"], x["venue_year"], x["created_at"]), reverse=True)
    final_catalog = curated_entries + imported

    CATALOG_PATH.write_text(
        json.dumps(final_catalog, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    size_mb = CATALOG_PATH.stat().st_size / (1024 * 1024)

    print(f"\nSUCCESS! Wrote {len(final_catalog)} total figures to catalog.json ({size_mb:.2f} MB) in {time.time() - t0:.1f}s")
    print(f"  Curated preserved: {len(curated_entries)} | TopConf imported: {len(imported)} | Exact-title duplicates skipped: {skipped_dup}")
    print("  By source_category:", Counter(x["source_category"] for x in final_catalog))
    print("  By figure_type:", Counter(x["figure_type"] for x in final_catalog))
    print("  By layout_topology:", Counter(x["layout_topology"] for x in final_catalog))
    print("  By color_family:", Counter(x["color_family"] for x in final_catalog))
    print("  By venue_year:", sorted(Counter(x["venue_year"] for x in final_catalog).items(), reverse=True))
    print("  By conference venue:", Counter(x["venue"] for x in final_catalog if x["source_category"] == "conference").most_common())


if __name__ == "__main__":
    main()
