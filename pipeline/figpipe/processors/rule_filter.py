from __future__ import annotations

import re

POSITIVE_PATTERNS = [
    r"\boverview\b",
    r"\bframework\b",
    r"\barchitecture\b",
    r"\bpipeline\b",
    r"\bmotivation\b",
    r"\bteaser\b",
    r"\bworkflow\b",
    r"\bflowchart\b",
    r"\bschematic\b",
    r"\bparadigm\b",
    r"\billustration\s+of\s+(our|the\s+proposed)\b",
    r"\bcomparison\s+between\s+existing\b",
    r"流程图",
    r"技术路线",
    r"总体框架",
    r"模型框架",
    r"网络结构",
    r"系统架构",
    r"求解思路",
    r"思维导图",
    r"整体方案",
    r"算法流程",
    r"研究框架",
]

NEGATIVE_PATTERNS = [
    r"\bablation\s+stud(y|ies)\b",
    r"\bconfusion\s+matrix\b",
    r"\broc\s+curve\b",
    r"\bpr\s+curve\b",
    r"\bt-sne\b",
    r"\bumap\b",
    r"\bhyper-?parameter\s+sensitivity\b",
    r"\btraining\s+loss\b",
    r"\bconvergence\s+curve\b",
    r"\bqualitative\s+(comparison|results)\s+on\b",
    r"消融实验",
    r"混淆矩阵",
    r"灵敏度分析",
    r"收敛曲线",
    r"参数敏感性",
    r"误差分布直方图",
]

POSITIVE_RE = re.compile("|".join(POSITIVE_PATTERNS), re.IGNORECASE)
NEGATIVE_RE = re.compile("|".join(NEGATIVE_PATTERNS), re.IGNORECASE)
FIRST_FIG_RE = re.compile(r"^(fig(ure|\.)?\s*1\b|图\s*1\b)", re.IGNORECASE)


def should_keep_candidate(figure_label: str, caption: str, figure_index: int = 1) -> tuple[bool, str]:
    """
    Stage-1 fast heuristic filter to eliminate pure experimental plots
    before calling paid Cloud Multimodal APIs.
    Returns (keep: bool, reason: str).
    """
    text = f"{figure_label} {caption}".strip()
    has_positive = bool(POSITIVE_RE.search(text))
    has_negative = bool(NEGATIVE_RE.search(text))
    is_first_fig = figure_index == 1 or bool(FIRST_FIG_RE.search(figure_label.strip()))

    if has_positive:
        return True, "matched_positive_keyword"

    if has_negative and not is_first_fig:
        return False, "matched_experimental_plot_keyword"

    if is_first_fig:
        return True, "first_figure_candidate"

    # Keep early paper figures (Fig 2 / Fig 3) when caption is non-trivial and not explicitly experimental
    if figure_index <= 3 and len(caption.strip()) >= 12 and not has_negative:
        return True, "early_figure_candidate"

    if not caption.strip() and figure_index <= 4:
        return True, "uncaptioned_early_figure"

    return False, "low_likelihood_caption"


def infer_fallback_type(figure_label: str, caption: str, source_category: str, figure_index: int) -> str:
    """Heuristic fallback figure_type classifier used in offline/mock dry-runs."""
    text = f"{figure_label} {caption}".lower()
    if any(k in text for k in ["flowchart", "workflow", "流程图", "技术路线", "求解思路", "算法流程"]):
        return "flowchart"
    if any(k in text for k in ["motivation", "teaser", "challenge", "existing", "vs.", "对比", "痛点"]):
        return "motivation"
    if any(k in text for k in ["module", "block", "attention", "layer", "子模块", "算子"]):
        return "module"
    if source_category == "math_modeling" and figure_index == 1:
        return "flowchart"
    if figure_index == 1 and "architecture" not in text and "framework" not in text:
        return "motivation"
    return "architecture"
