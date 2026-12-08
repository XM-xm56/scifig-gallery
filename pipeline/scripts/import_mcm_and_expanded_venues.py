from __future__ import annotations

import hashlib
import json
import shutil
import sys
import uuid
from pathlib import Path

from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

from figpipe.processors.image_resizer import create_tiered_derivatives
from figpipe.processors.palette import extract_palette_and_family

CACHE_DIR = ROOT_DIR / "pipeline" / ".cache"
CROPPED_MCM_DIR = CACHE_DIR / "mcm_clean_crops"
DERIV_DIR = CACHE_DIR / "batch3_derivatives"
SEED_DIR = ROOT_DIR / "web" / "public" / "seed"
SEED_IMG_DIR = SEED_DIR / "images"


def _stable_uuid(seed: str) -> str:
    return str(uuid.UUID(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]))


def _crop_box(src: Path, dst: Path, box: tuple[int, int, int, int]) -> Path:
    CROPPED_MCM_DIR.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        w, h = im.size
        x0, y0, x1, y1 = box
        cropped = im.crop((max(0, x0), max(0, y0), min(w, x1), min(h, y1)))
        cropped.save(dst)
    return dst


def prepare_clean_mcm_images() -> dict[str, Path]:
    CROPPED_MCM_DIR.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}

    # 2022-A #2200289: trim top 62px header ("Team # 2200289 Page 4 of 24")
    p22 = CACHE_DIR / "mcm_local_crops" / "team_2200289" / "p4_1_Figure_1.png"
    with Image.open(p22) as im:
        w, h = im.size
    out["mcm2022_2200289"] = _crop_box(p22, CROPPED_MCM_DIR / "mcm2022_2200289.png", (0, 62, w, h))

    # 2023-C #2300348: crop Figure 2 Our Work cleanly from p5_img1 (1700x2200)
    p23c = CACHE_DIR / "mcm_23_24_inspect" / "mcm_2023_C_2300348_p5_img1_1700x2200.png"
    out["mcm2023_2300348"] = _crop_box(p23c, CROPPED_MCM_DIR / "mcm2023_2300348.png", (205, 1320, 1495, 1955))

    # 2023-E #2301428: crop Figure 3 Flow Chart of Our Work from p5_img1 (1700x2200)
    p23e = CACHE_DIR / "mcm_23_24_inspect" / "mcm_2023_E_2301428_p5_img1_1700x2200.png"
    out["mcm2023_2301428"] = _crop_box(p23e, CROPPED_MCM_DIR / "mcm2023_2301428.png", (185, 438, 1518, 1038))

    # 2024-C #2401298: crop Figure 1 Framework of Our Work from p4_img1 (1587x2245)
    p24c = CACHE_DIR / "mcm_23_24_inspect" / "mcm_2024_C_2401298_p4_img1_1587x2245.png"
    out["mcm2024_2401298"] = _crop_box(p24c, CROPPED_MCM_DIR / "mcm2024_2401298.png", (185, 184, 1405, 1072))

    # 2025-E #2508861: trim top 38px stray text ("mechanism itself.")
    p25e = CACHE_DIR / "mcm_local_crops" / "team_2508861" / "p4_1_Figure_3.png"
    with Image.open(p25e) as im:
        w, h = im.size
    out["mcm2025_2508861"] = _crop_box(p25e, CROPPED_MCM_DIR / "mcm2025_2508861.png", (0, 38, w, h))

    # 2026-A #2600492: direct model.png + trimmed timeline p2_1_Figure_1.png
    out["mcm2026_2600492_arch"] = CACHE_DIR / "mcm_raw_downloads" / "2026_MCM_2600492_model.png"
    p26_tl = CACHE_DIR / "mcm_local_crops" / "team_2600492" / "p2_1_Figure_1.png"
    with Image.open(p26_tl) as im:
        w, h = im.size
    out["mcm2026_2600492_timeline"] = _crop_box(p26_tl, CROPPED_MCM_DIR / "mcm2026_2600492_tl.png", (20, 28, w - 20, h - 10))

    return out


def build_new_entries(mcm_paths: dict[str, Path]) -> list[dict]:
    v_dir = CACHE_DIR / "gh_batch3" / "venues"
    tgrs_img = CACHE_DIR / "mcm_2022_2026" / "extra_venues" / "gh_danfenghong_IEEE_TGRS_SpectralFormer" / "fig_1.png"
    flash_img = CACHE_DIR / "mcm_raw_downloads" / "neurips22_flashattention.jpg"

    return [
        # ==================== 2022 - 2026 MCM/ICM O-Prize Real Papers ====================
        {
            "src": mcm_paths["mcm2022_2200289"],
            "source_category": "math_modeling",
            "venue": "MCM/ICM (美赛)",
            "venue_year": 2022,
            "award_or_track": "O-Prize",
            "paper_title": "Game Theory in Cycling (2022 MCM Problem A Outstanding Winner #2200289)",
            "paper_authors": ["Team #2200289"],
            "external_id": "mcm:2022:2200289",
            "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2022/A/2200289.pdf",
            "github_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers",
            "license_code": "COMAP-Archive",
            "access_tier": "restricted_preview",
            "figure_label": "Figure 1 (Structure of Our Work)",
            "figure_type": "flowchart",
            "layout_topology": "left_to_right",
            "visual_styles": ["minimal_line"],
            "caption": "Figure 1: Structure of Our Work — branching from physiological power curve modeling to simulated annealing course strategy, weather sensitivity, and team time-trial extension.",
            "summary_zh": "2022 美赛 A 题 O 奖（#2200289）极简思维导图式 Our Work：以深蓝椭圆总起，向右用平滑曲线与大括号展开五大章节逻辑链。",
            "summary_en": "2022 MCM Problem A O-Prize minimalist mind-map roadmap branching into five analytical stages.",
            "design_takeaways": [
                "当比赛剩余时间紧张或偏重物理微分推导（A 题）时，这种『左总右分 + 底部粗蓝下划线节点 + 大括号归并子因素』的极简导图耗时不到 20 分钟，却极其清爽干练。",
                "全图严格限制在深海蓝与翠绿两种线条色，留白充足，比堆砌花哨边框更显数学功底。",
            ],
            "quality_score": 9,
            "domains": ["Physics/ODE", "Simulated Annealing", "Game Theory"],
            "created_at": "2026-11-25T10:35:00Z",
        },
        {
            "src": mcm_paths["mcm2023_2300348"],
            "source_category": "math_modeling",
            "venue": "MCM/ICM (美赛)",
            "venue_year": 2023,
            "award_or_track": "O-Prize",
            "paper_title": "Revitalizing a Classic Game: Uncovering the Secrets of Wordle through Data Analysis (#2300348)",
            "paper_authors": ["Team #2300348"],
            "external_id": "mcm:2023:2300348",
            "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2023/C/2300348.pdf",
            "github_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers",
            "license_code": "COMAP-Archive",
            "access_tier": "restricted_preview",
            "figure_label": "Figure 2 (Our Work)",
            "figure_type": "flowchart",
            "layout_topology": "multi_panel_grid",
            "visual_styles": ["flat_card", "tensor_math"],
            "caption": "Figure 2: Our work — 5-module technical framework integrating GRU time-series prediction, word attribute regression/boxplot screening, GSRF distribution prediction, and K-Means++ difficulty clustering.",
            "summary_zh": "2023 美赛 C 题 O 奖（#2300348）五模块分区虚线框 Our Work：按赛题小问划分为 5 个彩色渐变虚线子框，框间用 ✓/✗ 筛选箭头传递特征选择结果。",
            "summary_en": "2023 MCM Problem C O-Prize 5-panel dashed modular workflow linking GRU, attribute screening, Random Forest, and K-Means++.",
            "design_takeaways": [
                "美赛 C 题（数据分析题）高分模板：将 4 个小问拆成 5 个带浅色渐变底纹的绿色虚线框，在特征工程框底部直接画『✓ 保留特征 / ✗ 剔除特征』向下传入预测模型框，逻辑衔接极强！",
                "在每个子框内部嵌入微型箱线图、金字塔分级图与核心评分公式，让评委不翻后文就能看懂全篇方法组合。",
            ],
            "quality_score": 10,
            "domains": ["Data Science", "Time-Series", "Clustering"],
            "created_at": "2026-11-25T10:34:00Z",
        },
        {
            "src": mcm_paths["mcm2023_2301428"],
            "source_category": "math_modeling",
            "venue": "MCM/ICM (美赛)",
            "venue_year": 2023,
            "award_or_track": "O-Prize",
            "paper_title": "Recast Mystletainn to Fight the Artificial God of Light (2023 ICM Problem E O-Prize #2301428)",
            "paper_authors": ["Team #2301428"],
            "external_id": "mcm:2023:2301428",
            "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2023/E/2301428.pdf",
            "github_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers",
            "license_code": "COMAP-Archive",
            "access_tier": "restricted_preview",
            "figure_label": "Figure 3 (Flow Chart of Our Work)",
            "figure_type": "flowchart",
            "layout_topology": "multi_panel_grid",
            "visual_styles": ["flat_card", "minimal_line"],
            "caption": "Figure 3: Flow Chart of Our Work structured into Part 1 (Model preparation), Part 2 (LPA & LPI Model construction), and Part 3 (Result analysis & Strategy flyer).",
            "summary_zh": "2023 美赛 E 题 O 奖（#2301428）莫兰迪三分区工整框图：雾霾蓝（准备）+ 豆沙粉（核心建模）+ 灰豆绿（检验与传单）三块标题楣条严丝合缝拼合。",
            "summary_en": "2023 ICM Problem E O-Prize Morandi 3-block bento layout covering preparation, LPA/LPI modeling, and sensitivity analysis.",
            "design_takeaways": [
                "Bento（便当盒）式紧凑拼图：左上窄框放指标预处理、右上大框放核心双模型、底部通栏横框放灵敏度分析与政策传单，外轮廓构成一个完美对齐的矩形，版面极度干净。",
                "标题栏直接注明对应论文章节号『Part 2 (Section 5~6)』，把流程图同时当成全文视觉目录导航！",
            ],
            "quality_score": 9,
            "domains": ["Evaluation", "EWM-AHP", "Sustainability"],
            "created_at": "2026-11-25T10:33:00Z",
        },
        {
            "src": mcm_paths["mcm2024_2401298"],
            "source_category": "math_modeling",
            "venue": "MCM/ICM (美赛)",
            "venue_year": 2024,
            "award_or_track": "O-Prize",
            "paper_title": "\"Momentum\" Exists In Tennis Game As Residual Effect - A Dual-Temporal Bayesian Network Model (#2401298)",
            "paper_authors": ["Team #2401298"],
            "external_id": "mcm:2024:2401298",
            "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2024/C/2401298.pdf",
            "github_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers",
            "license_code": "COMAP-Archive",
            "access_tier": "restricted_preview",
            "figure_label": "Figure 1 (Framework of Our Work)",
            "figure_type": "flowchart",
            "layout_topology": "multi_panel_grid",
            "visual_styles": ["flat_card", "icon_rich"],
            "caption": "Figure 1: Framework of Our Work across Problem 1 (Probability Difference Evaluation), Problem 2 (Hypothesis Testing), Problem 3 (Momentum as Residual Effect), and Problem 4 (Generalization).",
            "summary_zh": "2024 美赛 C 题 O 奖（#2401298）马卡龙四象限赛题映射框架图：薄荷绿、暖杏黄、清透绿、樱花粉四块分区精准对应 Problem 1~4，右下角点缀网球主题插画。",
            "summary_en": "2024 MCM Problem C O-Prize pastel 4-quadrant framework mapping Problems 1-4 with stepped waterfall blocks.",
            "design_takeaways": [
                "四问并列型美赛题目的经典『2×2 不等高咬合拼图』：左列一上一下放 Problem 1 & 2，右列一上一下放 Problem 3 & 4，空间零浪费。",
                "在 Problem 3 框内用斜向阶梯排列（Variable Identification → Model Construction → Data Fitting → Data Inference）配合斜虚线汇聚至 Momentum Prediction，打破呆板的纯横平竖直。",
            ],
            "quality_score": 9,
            "domains": ["Bayesian Network", "Sports Analytics", "Statistics"],
            "created_at": "2026-11-25T10:32:00Z",
        },
        {
            "src": mcm_paths["mcm2025_2508861"],
            "source_category": "math_modeling",
            "venue": "MCM/ICM (美赛)",
            "venue_year": 2025,
            "award_or_track": "O-Prize",
            "paper_title": "Symphony of Eco-Agriculture: A New Music of Harmonious Coexistence (2025 ICM Problem E O-Prize #2508861)",
            "paper_authors": ["Team #2508861"],
            "external_id": "mcm:2025:2508861",
            "paper_url": "https://github.com/Catcat-Lee/Outstanding-Winner-Paper-for-Problem-E-at-ICM-2025/blob/main/2508861.pdf",
            "github_url": "https://github.com/Catcat-Lee/Outstanding-Winner-Paper-for-Problem-E-at-ICM-2025",
            "license_code": "Author-GitHub",
            "access_tier": "open_hd",
            "figure_label": "Figure 3 (Our Work Framework)",
            "figure_type": "flowchart",
            "layout_topology": "multi_panel_grid",
            "visual_styles": ["flat_card", "tensor_math", "icon_rich"],
            "caption": "Figure 3: Our Work Framework Diagram encompassing Task 1 (FATE Ecosystem Model), Task 2 (Species Return Simulation), Task 3 (Biodiversity Synergy), Sensitivity Analysis, Task 4 (COMAP Optimization), and Task 5 (Farmer Letter).",
            "summary_zh": "2025 美赛 E 题 O 奖（#2508861）教科书级五任务全景 Our Work：冰蓝、豆绿、暖黄、淡紫、青绿五组圆角胶囊角标（Task 1~5）统筹微分动力学、多目标规划与农场主信件。",
            "summary_en": "2025 ICM Problem E O-Prize 5-task master framework integrating Lotka-Volterra food webs, multi-objective optimization, and policy letter.",
            "design_takeaways": [
                "近两年美赛 O 奖最推崇的『高颜值复合信息流』：每个虚线大框左上角统一佩戴灰色胶囊徽章（Task 1 ~ Task 5），内部同时融合模型缩写首字母下划线（FATE / COMAP）、网格热力示意、物种小插画与积分目标函数公式！",
                "右下角专门留出一个精致的信封插画格（Task 5: A Letter To The Farmers），直观呼应美赛非技术性文书交付要求。",
            ],
            "quality_score": 10,
            "domains": ["Ecosystem ODE", "Multi-Objective Optimization", "Sustainability"],
            "created_at": "2026-11-25T10:31:00Z",
        },
        {
            "src": mcm_paths["mcm2026_2600492_arch"],
            "source_category": "math_modeling",
            "venue": "MCM/ICM (美赛)",
            "venue_year": 2026,
            "award_or_track": "2026 Featured",
            "paper_title": "SRH-DWN: An Adaptive Logistics Framework for Sustainable Lunar Colonization (2026 MCM Problem A #2600492)",
            "paper_authors": ["Team #2600492"],
            "external_id": "mcm:2026:2600492:arch",
            "paper_url": "https://github.com/RamessesN/MCM2026-Eve_Of_Artemis/blob/main/paper/2600492.pdf",
            "github_url": "https://github.com/RamessesN/MCM2026-Eve_Of_Artemis",
            "license_code": "Author-GitHub",
            "access_tier": "open_hd",
            "figure_label": "Figure 2 (4-Layer Architecture)",
            "figure_type": "architecture",
            "layout_topology": "cyclic_iterative",
            "visual_styles": ["isometric_3d", "icon_rich", "flat_card"],
            "caption": "Figure 2: Architectural visualization of the SRH-DWN framework orchestrating Layer 1 Stochastic Physics Emulator, Layer 2 Metric Homogenization Funnel, Layer 3 Dynamic Weight Network, and Layer 4 Feasibility Gating with top feedback.",
            "summary_zh": "2026 美赛 A 题四层递进+顶部跨层反馈闭环架构图：深蓝→青绿→琥珀橙→酒红四色等宽立柱依次推进，顶部一条醒目红虚线弧实现不可行解拓扑重配置。",
            "summary_en": "2026 MCM 4-column layered simulation-optimization architecture bridged by an overarching feedback reconfiguration arc.",
            "design_takeaways": [
                "四柱并列渐进色（宝蓝 → 孔雀青 → 活力橙 → 勃艮第红）视觉冲击力极强，每一层内部用一个核心具象视觉符号（骰子噪声 → 归一化漏斗 → 天平动态权重 → 阀门准入开关）秒懂数学机理！",
                "当末端门控出现失败分支（Critical Failure）时，从第 4 层顶部拉一条跨全图的粗虚线拱形箭头回到第 1 层，瞬间让静态流水线升级为自适应闭环系统。",
            ],
            "quality_score": 10,
            "domains": ["Stochastic Simulation", "Logistics Optimization", "Aerospace"],
            "created_at": "2026-11-25T10:36:00Z",
        },
        # ==================== Newly Added Top Journals & Top Conferences ====================
        {
            "src": v_dir / "gh_JinmiaoChenLab_GraphST" / "fig_1.jpg",
            "source_category": "journal",
            "venue": "Nature Communications",
            "venue_year": 2023,
            "award_or_track": None,
            "paper_title": "Spatially informed clustering, integration, and deconvolution of spatial transcriptomics with GraphST",
            "paper_authors": ["Yahui Long", "Kok Siong Ang", "Mengwei Li", "Kian Long Kelvin Chong", " Sethi", "Jinmiao Chen"],
            "external_id": "doi:10.1038/s41467-023-36796-3",
            "paper_url": "https://doi.org/10.1038/s41467-023-36796-3",
            "github_url": "https://github.com/JinmiaoChenLab/GraphST",
            "license_code": "MIT",
            "access_tier": "open_hd",
            "figure_label": "Fig. 1 (GraphST Overview)",
            "figure_type": "architecture",
            "layout_topology": "multi_panel_grid",
            "visual_styles": ["flat_card", "real_sample_embedded", "tensor_math"],
            "caption": "Overview of GraphST: (A) self-supervised contrastive GNN representation learning, (B) vertical & horizontal spatial batch integration, (C) scRNA-seq cell-type deconvolution, and (D) downstream spatial tasks.",
            "summary_zh": "Nature Communications 生信图神经网络全景图：左侧纵向排布 A/B/C 三大核心算法工作流，右侧通栏竖框 D 汇总三大下游空间转录组应用场景。",
            "summary_en": "Nature Communications 4-panel spatial GNN overview pairing left methodological pipelines (A-C) with right downstream tasks (D).",
            "design_takeaways": [
                "Nature 子刊方法学论文最经典的『左三横 + 右一竖』黄金分割构图：左边 A/B/C 讲方法是怎么算的（灰底渐变圆角步骤块），右边竖栏 D 集中展示该方法能解决哪三类实际科学问题。",
                "正负样本对比学习采用柔和草绿（positive pair）与淡薰衣草紫（negative pair）矩阵块配推拉箭头（Push / Pull），清晰优雅。",
            ],
            "quality_score": 10,
            "domains": ["Bioinformatics", "Graph", "Contrastive Learning"],
            "created_at": "2026-11-25T10:30:30Z",
        },
        {
            "src": v_dir / "gh_danfenghong_IEEE_TPAMI_SpectralGPT" / "fig_1.jpg",
            "source_category": "journal",
            "venue": "IEEE TPAMI",
            "venue_year": 2024,
            "award_or_track": "ESI Highly Cited",
            "paper_title": "SpectralGPT: Spectral Remote Sensing Foundation Model",
            "paper_authors": ["Danfeng Hong", "Bing Zhang", "Xuyang Li", "Yuxuan Li", "Chenyu Li", "Jing Yao", "Naoto Yokoya", "Hao Li", "Pedram Ghamisi", "Xiuping Jia", "Antonio Plaza", "Jocelyn Chanussot"],
            "external_id": "doi:10.1109/TPAMI.2024.3362475",
            "paper_url": "https://doi.org/10.1109/TPAMI.2024.3362475",
            "github_url": "https://github.com/danfenghong/IEEE_TPAMI_SpectralGPT",
            "license_code": "Apache-2.0",
            "access_tier": "open_hd",
            "figure_label": "Fig. 1 (Workflow & 3D MAE)",
            "figure_type": "architecture",
            "layout_topology": "top_to_bottom",
            "visual_styles": ["real_sample_embedded", "isometric_3d", "flat_card"],
            "caption": "Progressive pretraining workflow of SpectralGPT across fMoW and BigEarthNet with four downstream task heads (top), and zoomed-in 3D spectral-wise tensor masking encoder-decoder architecture (bottom).",
            "summary_zh": "IEEE TPAMI 高被引遥感大模型框架图：上层展示渐进式多数据集预训练与 4 类下游任务头，下层虚线展开 3D 光谱立方体掩码自编码（MAE）内部网络。",
            "summary_en": "IEEE TPAMI foundation model diagram combining progressive pretraining/downstream heads (top) with 3D masked autoencoder internals (bottom).",
            "design_takeaways": [
                "预训练大模型（Foundation Model）全要素标准图：上半部交代『数据规模 + 渐进训练策略 + 多任务微调出口』，下半部用三层嵌套放大（Encoder → Block_2 → Norm/MHSA/MLP）把网络细节彻底摊开。",
                "3D 高光谱张量掩码通过『彩色光谱切片 + 黑白斜线阴影格（Masked Patches）』直观呈现空间-光谱联合掩码机制。",
            ],
            "quality_score": 10,
            "domains": ["Remote Sensing", "CV", "Foundation Model"],
            "created_at": "2026-11-25T10:30:20Z",
        },
        {
            "src": tgrs_img,
            "source_category": "journal",
            "venue": "IEEE TGRS",
            "venue_year": 2022,
            "award_or_track": "ESI Hot Paper",
            "paper_title": "SpectralFormer: Rethinking Hyperspectral Image Classification with Transformers",
            "paper_authors": ["Danfeng Hong", "Zhu Han", "Jing Yao", "Lianru Gao", "Bing Zhang", "Antonio Plaza", "Jocelyn Chanussot"],
            "external_id": "doi:10.1109/TGRS.2021.3130716",
            "paper_url": "https://doi.org/10.1109/TGRS.2021.3130716",
            "github_url": "https://github.com/danfenghong/IEEE_TGRS_SpectralFormer",
            "license_code": "Apache-2.0",
            "access_tier": "open_hd",
            "figure_label": "Fig. 2 (CAF Architecture)",
            "figure_type": "architecture",
            "layout_topology": "left_to_right",
            "visual_styles": ["flat_card", "minimal_line"],
            "caption": "SpectralFormer architecture featuring Group-wise Spectral Embedding (GSE), Cross-layer Adaptive Fusion (CAF) skip connections across Transformer encoders, and detailed encoder block on the right.",
            "summary_zh": "IEEE TGRS 高被引跨层融合 Transformer 架构图：左栏自下而上展示波段分组嵌入与红色 CAF 跨层跳连，右栏竖虚线隔离展示标准编码器内部块。",
            "summary_en": "IEEE TGRS SpectralFormer diagram highlighting red Cross-layer Adaptive Fusion skip modules and right-side encoder zoom-in.",
            "design_takeaways": [
                "突出单一核心改进点的高明配色法：背景主干全部采用柔和的豆绿、浅粉紫与暖灰，唯独把本文核心创新模块『CAF』涂成高饱和正红色并配虚线跨层箭头，审稿人一眼锁定创新位置！",
            ],
            "quality_score": 9,
            "domains": ["Remote Sensing", "Transformer"],
            "created_at": "2026-11-25T10:30:10Z",
        },
        {
            "src": v_dir / "gh_fundamentalvision_BEVFormer" / "fig_1.png",
            "source_category": "conference",
            "venue": "ECCV",
            "venue_year": 2022,
            "award_or_track": "Oral",
            "paper_title": "BEVFormer: Learning Bird's-Eye-View Representation from Multi-Camera Images via Spatiotemporal Transformers",
            "paper_authors": ["Zhiqi Li", "Wenhai Wang", "Hongyang Li", "Enze Xie", "Chonghao Sima", "Tong Lu", "Yu Qiao", "Jifeng Dai"],
            "external_id": "arxiv:2203.17270",
            "paper_url": "https://arxiv.org/abs/2203.17270",
            "github_url": "https://github.com/fundamentalvision/BEVFormer",
            "license_code": "Apache-2.0",
            "access_tier": "open_hd",
            "figure_label": "Figure 2 (BEVFormer Architecture)",
            "figure_type": "architecture",
            "layout_topology": "left_to_right",
            "visual_styles": ["isometric_3d", "flat_card", "real_sample_embedded"],
            "caption": "Overall architecture of BEVFormer integrating grid-shaped BEV queries, Temporal Self-Attention with history BEV features, and Spatial Cross-Attention across multi-camera views.",
            "summary_zh": "ECCV Oral 自动驾驶经典 BEVFormer 架构图：左中展示六路环视特征输入与 6 层堆叠编码器，右侧上下并列两个 3D 网格透视图直观解释空间交叉注意力与时序自注意力。",
            "summary_en": "ECCV Oral BEVFormer diagram combining central stacked encoder layers with 3D perspective voxel query illustrations on the right.",
            "design_takeaways": [
                "涉及三维空间投影或网格查询（Grid/Voxel Query）的视觉论文范本：不要只画扁平的 Attention 框，像右图 (b)(c) 一样画出带透视角度的 3D 彩色网格立方体并高亮单个查询柱 (x,y)，空间几何关系一目了然。",
            ],
            "quality_score": 10,
            "domains": ["CV", "Autonomous Driving", "3D Vision"],
            "created_at": "2026-11-25T10:29:50Z",
        },
        {
            "src": v_dir / "gh_HKUDS_UrbanGPT" / "fig_1.png",
            "source_category": "conference",
            "venue": "KDD",
            "venue_year": 2024,
            "award_or_track": None,
            "paper_title": "UrbanGPT: Spatio-Temporal Large Language Models",
            "paper_authors": ["Zhonghang Li", "Lianghao Xia", "Jiabin Tang", "Yong Xu", "Lei Shi", "Long Xia", "Dawei Yin", "Chao Huang"],
            "external_id": "arxiv:2403.00813",
            "paper_url": "https://arxiv.org/abs/2403.00813",
            "github_url": "https://github.com/HKUDS/UrbanGPT",
            "license_code": "Apache-2.0",
            "access_tier": "open_hd",
            "figure_label": "Figure 2 (UrbanGPT Framework)",
            "figure_type": "architecture",
            "layout_topology": "left_to_right",
            "visual_styles": ["flat_card", "icon_rich", "isometric_3d"],
            "caption": "Overall framework of UrbanGPT comprising Spatio-Temporal Dependency Encoder, Spatio-Temporal Instruction-Tuning, and Zero-Shot Cross-City Prediction.",
            "summary_zh": "KDD 时空大模型三栏式暖陶土莫兰迪架构图：按『时空编码器 → 指令微调对齐 → 跨城零样本预测』分三列等高虚线框推进，兼具学术严谨与信息图表美感。",
            "summary_en": "KDD 3-column warm terracotta Morandi framework spanning spatio-temporal encoding, instruction tuning, and cross-city zero-shot transfer.",
            "design_takeaways": [
                "数据挖掘顶会（KDD / WWW / SIGIR）高分三段式构图：全图用竖虚线均分为左中右三个阶段，统一使用低饱和暖陶土粉棕 + 燕麦米灰配色，高级感拉满。",
            ],
            "quality_score": 10,
            "domains": ["Spatio-Temporal", "LLM", "Urban Computing"],
            "created_at": "2026-11-25T10:29:40Z",
        },
        {
            "src": v_dir / "gh_PKU-YuanGroup_Video-LLaVA" / "fig_1.png",
            "source_category": "conference",
            "venue": "EMNLP",
            "venue_year": 2024,
            "award_or_track": None,
            "paper_title": "Video-LLaVA: Learning United Visual Representation by Alignment Before Projection",
            "paper_authors": ["Bin Lin", "Yang Ye", "Bin Zhu", "Jiaxi Cui", "Munan Ning", "Peng Jin", "Li Yuan"],
            "external_id": "arxiv:2311.10122",
            "paper_url": "https://arxiv.org/abs/2311.10122",
            "github_url": "https://github.com/PKU-YuanGroup/Video-LLaVA",
            "license_code": "Apache-2.0",
            "access_tier": "open_hd",
            "figure_label": "Figure 1 (Teaser & Radar)",
            "figure_type": "motivation",
            "layout_topology": "dual_branch_compare",
            "visual_styles": ["flat_card", "real_sample_embedded", "icon_rich"],
            "caption": "(a) Illustration of Video-LLaVA aligning image and video representations into a unified LanguageBind encoder space prior to LLM projection; (b) multi-benchmark radar comparison across 9 image/video QA datasets.",
            "summary_zh": "EMNLP 多模态大模型标准首页 Teaser：左栏自下而上展示图文视频统一对齐架构与对话实例（红蓝高亮对应视觉证据），右栏配双域分割雷达图展示全榜单领先。",
            "summary_en": "EMNLP multimodal teaser combining a concrete QA architecture stack on the left with a split Image/Video benchmark radar chart on the right.",
            "design_takeaways": [
                "多模态论文首页黄金组合『左架构样例 + 右全面雷达图』：在模型输出气泡中用红字和蓝字分别高亮来自 Video 和 Image 的推理细节，并在雷达图中用一条斜虚线巧妙划分 Image 榜单半区与 Video 榜单半区！",
            ],
            "quality_score": 9,
            "domains": ["Multimodal", "Video-LLM", "NLP"],
            "created_at": "2026-11-25T10:29:30Z",
        },
        {
            "src": v_dir / "gh_HKUDS_LightRAG" / "fig_1.png",
            "source_category": "conference",
            "venue": "EMNLP",
            "venue_year": 2025,
            "award_or_track": None,
            "paper_title": "LightRAG: Simple and Fast Retrieval-Augmented Generation",
            "paper_authors": ["Zirui Guo", "Lianghao Xia", "Yanhua Yu", "Tu Ao", "Chao Huang"],
            "external_id": "arxiv:2410.05779:arch",
            "paper_url": "https://arxiv.org/abs/2410.05779",
            "github_url": "https://github.com/HKUDS/LightRAG",
            "license_code": "MIT",
            "access_tier": "open_hd",
            "figure_label": "Figure 1 (LightRAG Architecture)",
            "figure_type": "architecture",
            "layout_topology": "left_to_right",
            "visual_styles": ["flat_card", "minimal_line"],
            "caption": "Overall architecture of LightRAG integrating Graph-based Text Indexing (entity/relation extraction, LLM profiling, deduplication) and Dual-level Retrieval Paradigm (low-level & high-level keys).",
            "summary_zh": "LightRAG 高引用知识图谱检索增强生成架构图：从左到右一气呵成串联『文本三路算子抽取 → 索引知识图谱节点卡片 → 高低双层键值检索 → 结构化上下文拼装』。",
            "summary_en": "Left-to-right LightRAG architecture linking graph-based text indexing with dual-level key retrieval.",
            "design_takeaways": [
                "在文本/NLP 框架图中直接嵌入一个贯穿全图的微型真实案例（如『Beekeeper 养蜂人与蜜蜂』），让抽象的 D(·)/P(·)/R(·) 算子、图节点属性卡片与高低层检索词全部围绕同一个具体例子展开，可读性极佳！",
            ],
            "quality_score": 10,
            "domains": ["NLP", "RAG", "Knowledge Graph"],
            "created_at": "2026-11-25T10:29:20Z",
        },
        {
            "src": flash_img,
            "source_category": "conference",
            "venue": "NeurIPS",
            "venue_year": 2022,
            "award_or_track": "Oral",
            "paper_title": "FlashAttention: Fast and Memory-Efficient Exact Attention with IO-Awareness",
            "paper_authors": ["Tri Dao", "Daniel Y. Fu", "Stefano Ermon", "Atri Rudra", "Christopher Ré"],
            "external_id": "arxiv:2205.14135",
            "paper_url": "https://arxiv.org/abs/2205.14135",
            "github_url": "https://github.com/Dao-AILab/flash-attention",
            "license_code": "BSD-3-Clause",
            "access_tier": "open_hd",
            "figure_label": "Figure 1 (FlashAttention Tiling)",
            "figure_type": "motivation",
            "layout_topology": "left_to_right",
            "visual_styles": ["minimal_line", "tensor_math"],
            "caption": "Left: GPU Memory Hierarchy (SRAM vs HBM vs DRAM). Middle: FlashAttention block-tiling outer/inner loop computing exact softmax on fast SRAM. Right: GPT-2 latency speedup via kernel fusion.",
            "summary_zh": "NeurIPS Oral 系统级经典神图 FlashAttention：『左硬件存储金字塔痛点 + 中分块内外循环算法图解 + 右延迟收益对比柱』三段式闭环说服链。",
            "summary_en": "Classic 3-part systems ML diagram: GPU memory pyramid (why), SRAM block tiling loop (how), and fused speedup (result).",
            "design_takeaways": [
                "系统优化与算法加速类论文的满分叙事三联画：左 1/3 用橙绿青金字塔讲硬件带宽鸿沟（Why），中 1/3 用同色系方块流向讲分块搬运算法（How），右 1/3 放极简两根堆叠柱验证加速效果（Result），颜色在三栏间严格一一对应（橙色=SRAM，绿色=HBM）！",
            ],
            "quality_score": 10,
            "domains": ["Systems ML", "LLM", "GPU Kernel"],
            "created_at": "2026-11-25T10:29:10Z",
        },
        {
            "src": v_dir / "gh_cure-lab_LTSF-Linear" / "fig_1.png",
            "source_category": "conference",
            "venue": "AAAI",
            "venue_year": 2023,
            "award_or_track": "Oral",
            "paper_title": "Are Transformers Effective for Time Series Forecasting? (LTSF-Linear)",
            "paper_authors": ["Ailing Zeng", "Muxi Chen", "Lei Zhang", "Qiang Xu"],
            "external_id": "arxiv:2205.13504",
            "paper_url": "https://arxiv.org/abs/2205.13504",
            "github_url": "https://github.com/cure-lab/LTSF-Linear",
            "license_code": "Apache-2.0",
            "access_tier": "open_hd",
            "figure_label": "Figure 2 (Linear Mapping)",
            "figure_type": "module",
            "layout_topology": "top_to_bottom",
            "visual_styles": ["minimal_line"],
            "caption": "Illustration of the basic one-layer temporal linear model mapping History L timesteps directly to Future T timesteps via weighted fully-connected links.",
            "summary_zh": "AAAI Oral 极简主义单栏小图典范：用大括号、虚线时间分割线与全连接二分图圆点，以最干净的几何语言表达极简线性基线。",
            "summary_en": "Minimalist AAAI Oral bipartite node diagram illustrating direct linear projection across temporal horizons.",
            "design_takeaways": [
                "极简模型不要强行画复杂框图：深蓝灰色圆点 + 暗红圆角外框 + 上下对称花括号标注输入输出长度 L 与 T，5 秒钟让读者看懂数学本质。",
            ],
            "quality_score": 8,
            "domains": ["Time-Series", "Deep Learning"],
            "created_at": "2026-11-25T10:29:05Z",
        },
    ]


def main() -> None:
    DERIV_DIR.mkdir(parents=True, exist_ok=True)
    SEED_IMG_DIR.mkdir(parents=True, exist_ok=True)

    mcm_paths = prepare_clean_mcm_images()
    entries = build_new_entries(mcm_paths)

    catalog_path = SEED_DIR / "catalog.json"
    existing: list[dict] = json.loads(catalog_path.read_text(encoding="utf-8")) if catalog_path.is_file() else []

    new_ext_ids = {e["external_id"] for e in entries}
    kept = [row for row in existing if row.get("external_id") not in new_ext_ids]

    imported: list[dict] = []
    for item in entries:
        src: Path = item["src"]
        if not src.is_file():
            raise FileNotFoundError(f"Missing image: {src}")

        fig_uuid = _stable_uuid(f"{item['external_id']}::{item['figure_label']}")
        paper_uuid = _stable_uuid(item["external_id"])

        swatches, color_family = extract_palette_and_family(src, top_k=5)
        thumb_w = 820 if item["source_category"] == "math_modeling" else 680
        thumb_p, hd_p, w, h = create_tiered_derivatives(
            src_image=src,
            out_dir=DERIV_DIR,
            file_stem=f"b3_{fig_uuid[:10]}",
            access_tier=item["access_tier"],
            thumb_max_width=thumb_w,
        )

        dst_thumb = SEED_IMG_DIR / thumb_p.name
        shutil.copy2(thumb_p, dst_thumb)
        thumb_url = f"/seed/images/{thumb_p.name}"

        hd_url: str | None = None
        if hd_p is not None and item["access_tier"] == "open_hd":
            dst_hd = SEED_IMG_DIR / hd_p.name
            shutil.copy2(hd_p, dst_hd)
            hd_url = f"/seed/images/{hd_p.name}"

        rec = {
            "id": fig_uuid,
            "paper_id": paper_uuid,
            "figure_label": item["figure_label"],
            "figure_type": item["figure_type"],
            "layout_topology": item["layout_topology"],
            "visual_styles": item["visual_styles"],
            "color_palette": [s.to_dict() for s in swatches],
            "color_family": color_family,
            "thumb_url": thumb_url,
            "hd_url": hd_url,
            "width": w,
            "height": h,
            "caption": item["caption"],
            "summary_zh": item["summary_zh"],
            "summary_en": item["summary_en"],
            "design_takeaways": item["design_takeaways"],
            "quality_score": item["quality_score"],
            "source_category": item["source_category"],
            "venue": item["venue"],
            "venue_year": item["venue_year"],
            "award_or_track": item["award_or_track"],
            "paper_title": item["paper_title"],
            "paper_authors": item["paper_authors"],
            "external_id": item["external_id"],
            "paper_url": item["paper_url"],
            "github_url": item["github_url"],
            "license_code": item["license_code"],
            "access_tier": item["access_tier"],
            "domains": item["domains"],
            "created_at": item["created_at"],
        }
        imported.append(rec)
        print(f"[IMPORTED] {rec['venue']} {rec['venue_year']} | {rec['paper_title'][:42]} -> {rec['color_family']}")

    merged = imported + kept
    catalog_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nTotal gallery count: {len(merged)} figures (added {len(imported)} new MCM 2022-2026 & expanded venue figures)!")


if __name__ == "__main__":
    main()
