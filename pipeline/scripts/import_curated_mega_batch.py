from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

from figpipe.processors.image_resizer import create_tiered_derivatives  # noqa: E402
from figpipe.processors.palette import extract_palette_and_family  # noqa: E402

CATALOG_PATH = ROOT_DIR / "web" / "public" / "seed" / "catalog.json"
IMAGES_DIR = ROOT_DIR / "web" / "public" / "seed" / "images"
MEGA_VENUES = ROOT_DIR / "pipeline" / ".cache" / "mega_batch" / "venues"
WAVE2_DIR = ROOT_DIR / "pipeline" / ".cache" / "wave2_batch"
WAVE2_VENUES = WAVE2_DIR / "venues"

# Remove non-O-Prize / watermarked / plain MCM items AND synthetic placeholder SVGs in journal/conference/MCM
REMOVE_EXTERNAL_IDS = {
    # MCM items failing strict "only pretty, watermark-free O-Prize flowcharts" rule:
    "mcm:2022:2200289",           # sparse plain mindmap
    "mcm:2023:2301428",           # corner watermark
    "mcm:2024:2401298",           # corner watermark
    "mcm:2026:2600492:arch",      # non-O-Prize participant architecture diagram
    "mcm:2026:problem-e-2610482", # synthetic seed SVG
    # Synthetic seed SVGs for journal/conference (replaced by 100% real GitHub papers):
    "arxiv:2602.08412",
    "arxiv:2510.19304",
    "arxiv:2601.11209",
    "doi:10.1038/s41467-025-99001-x",
    "doi:10.1109/TPAMI.2025.0001234",
    "arxiv:2505.04921",
}


def _det_uuid(namespace_key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"scifig-gallery:{namespace_key}"))


def _prepare_clean_2500759() -> Path:
    src = WAVE2_DIR / "clean_2500759.png"
    out = WAVE2_DIR / "spotless_2500759.png"
    with Image.open(src) as im:
        arr = np.array(im.convert("RGB"))
        h, w, _ = arr.shape
        # Clear tiny empty bottom-right margin corner far below 'Advice for IOC'
        arr[int(h * 0.86) :, int(w * 0.85) :] = 255
        Image.fromarray(arr).save(out)
    return out


CURATED_ITEMS: list[dict] = [
    # ==================== MCM/ICM Official O-Prize Clean High-Aesthetic Flowcharts ====================
    {
        "external_id": "mcm:2025:2504223",
        "src_path": WAVE2_DIR / "clean_2504223.png",
        "figure_label": "Figure 1 (Our Work Framework)",
        "figure_type": "flowchart",
        "layout_topology": "multi_panel_grid",
        "visual_styles": ["flat_card", "minimal_line"],
        "source_category": "math_modeling",
        "venue": "MCM/ICM (美赛)",
        "venue_year": 2025,
        "award_or_track": "O-Prize",
        "paper_title": "Changing Rules on the Virtual Battlefield (2025 ICM Problem F Outstanding Winner #2504223)",
        "paper_authors": ["Team #2504223"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2025/F/2504223.pdf",
        "github_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers",
        "license_code": "COMAP-Archive",
        "access_tier": "restricted_preview",
        "quality_score": 10,
        "domains": ["Cybersecurity Policy", "SEM & Survival Analysis", "Multi-period DID"],
        "caption": "Figure 1: Four-quadrant technical workflow covering Global Cybercrime Distribution (VBGMM & Multilevel Regression), Multi-period DID & Cox Survival Policy Modeling, Demographic SEM, and National Policy Synthesis.",
        "summary_zh": "2025 美赛 F 题 O 奖（#2504223）四象限虚线框总流程图：暖米黄、鼠尾草绿、冰川蓝、樱花粉四大低饱和色块通过宽体浅灰绿箭头顺时针咬合流转。",
        "summary_en": "2025 ICM Problem F O-Prize 4-quadrant pastel dashed workflow linking VBGMM, Multi-period DID, Cox survival, and SEM.",
        "design_takeaways": [
            "交叉政策题（F 题）高分四象限范式：左上『分布特征识别』→ 左下『政策因果效应（DID + 生存分析）』→ 右上『人口社会学结构方程（SEM）』→ 右下『政策规律提炼』，逻辑环环相扣。",
            "每个象限采用同色系深浅两级卡片（如浅绿底配深森绿重点结论卡、奶油底配琥珀棕核心产出卡），无需复杂图标也能一眼锚定每问核心产出。",
        ],
        "created_at": "2026-11-25T14:55:00Z",
    },
    {
        "external_id": "mcm:2025:2500759",
        "src_path": None,  # filled dynamically by _prepare_clean_2500759()
        "figure_label": "Figure 1 (Flow Chart of Our Work)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["minimal_line", "icon_rich", "flat_card"],
        "source_category": "math_modeling",
        "venue": "MCM/ICM (美赛)",
        "venue_year": 2025,
        "award_or_track": "O-Prize",
        "paper_title": "Olympic Multi-dimensional Predictive Integrator (2025 MCM Problem C Outstanding Winner #2500759)",
        "paper_authors": ["Team #2500759"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2025/C/2500759.pdf",
        "github_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers",
        "license_code": "COMAP-Archive",
        "access_tier": "restricted_preview",
        "quality_score": 10,
        "domains": ["Sports Analytics", "PCA-LSTM-XGBoost", "Causal DID & SHAP"],
        "caption": "Figure 1: The Flow Chart of Our Work progressing across Prepare, Task 1 (PCA + LSTM + XGBoost-Bootstrap), Task 2 (Zero-Breakthrough Rank Sum Test), Task 3 (SHAP), and Task 4 & 5 (DID Coaching Fusion & IOC Advice).",
        "summary_zh": "2025 美赛 C 题 O 奖（#2500759）学院蓝极简图标步进式流程图：双排六节点扁平线性图标串联起奥运奖牌区间预测、零突破检验、SHAP 归因与教练效应 DID。",
        "summary_en": "2025 MCM Problem C O-Prize clean slate-blue icon-stepped workflow uniting LSTM-XGBoost intervals, SHAP, and DID.",
        "design_takeaways": [
            "极度克制的『单色学院蓝 + 顶部扁平线性图标』风格：去掉厚重大外框，改用深蓝长直箭头串联六个等距阶段图标，呼吸感与现代感拉满。",
            "在 Task 1 主节点下方用上下两层小圆角胶囊（上层模型链 PCA ↔ LSTM ↔ XGBoost，下层 10 折交叉验证指标）自然托起局部细节，主次分明。",
        ],
        "created_at": "2026-11-25T14:54:00Z",
    },
    {
        "external_id": "mcm:2022:2203120",
        "src_path": WAVE2_DIR / "clean_2203120.png",
        "figure_label": "Figure 2 (Overall Structure)",
        "figure_type": "flowchart",
        "layout_topology": "center_radial",
        "visual_styles": ["flat_card", "minimal_line"],
        "source_category": "math_modeling",
        "venue": "MCM/ICM (美赛)",
        "venue_year": 2022,
        "award_or_track": "O-Prize",
        "paper_title": "Trading Strategy Model Based on Dynamic Programming (2022 MCM Problem C Outstanding Winner #2203120)",
        "paper_authors": ["Team #2203120"],
        "paper_url": "https://github.com/WinstonCHEN1/MCM_papers/blob/main/2022/2203120.pdf",
        "github_url": "https://github.com/WinstonCHEN1/MCM_papers",
        "license_code": "COMAP-Archive",
        "access_tier": "restricted_preview",
        "quality_score": 9,
        "domains": ["Quantitative Trading", "ARIMA", "Dynamic Programming"],
        "caption": "Figure 2: Overall structure integrating Price Prediction Model (left blue), Dynamic Programming Strategy Model branching into Conservative/Risk strategies (center orange), Transaction Cost Sensitivity (right green), and Optimization Proof (bottom yellow).",
        "summary_zh": "2022 美赛 C 题 O 奖（#2203120）四色向心汇聚式流程图：雾霾蓝（ARIMA 预测）、蜜桃橙（动态规划双策略）、豆沙绿（交易成本灵敏度）与奶酪黄（最优性证明）四向联动。",
        "summary_en": "2022 MCM Problem C O-Prize four-color hub-and-spoke workflow converging ARIMA forecasting and cost sensitivity onto dynamic programming.",
        "design_takeaways": [
            "当论文围绕一个核心决策模型展开时，把『策略主模型』置于正中暖橙色视觉中心，左输入预测趋势、右注入参数 α 灵敏度、下承接鲁棒性证明，比流水账单列更具结构张力。",
            "卡片填充色与边框色、文字色采用同色相『20% 浅底 + 80% 深字』配比，圆角统一，清爽易读。",
        ],
        "created_at": "2026-11-25T14:53:00Z",
    },

    # ==================== Top Journals (Nature Portfolio / IEEE Trans) ====================
    {
        "external_id": "doi:10.1038/s41591-024-03233-x",
        "src_path": WAVE2_VENUES / "mims-harvard__TxGNN" / "cand_1.png",
        "figure_label": "Fig. 1 (TxGNN Overview & Motivation)",
        "figure_type": "motivation",
        "layout_topology": "multi_panel_grid",
        "visual_styles": ["icon_rich", "flat_card", "minimal_line"],
        "source_category": "journal",
        "venue": "Nature Medicine",
        "venue_year": 2024,
        "award_or_track": "Featured",
        "paper_title": "A foundation model for clinician-centered drug repurposing (TxGNN)",
        "paper_authors": ["Kexin Huang", "Payal Chandak", "Qianwen Wang", "Marinka Zitnik"],
        "paper_url": "https://doi.org/10.1038/s41591-024-03233-x",
        "github_url": "https://github.com/mims-harvard/TxGNN",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "quality_score": 10,
        "domains": ["Biomedicine", "Graph Foundation Model", "Drug Discovery"],
        "caption": "Fig. 1: (a) Drug repurposing premise, (b) Existing AI vs. Zero-shot drug repurposing for diseases with zero treatments, (c) TxGNN Predictor & Explainer mechanistic path, and (d) PrimeKG multi-relational medical knowledge graph.",
        "summary_zh": "Nature Medicine 零样本药物重定位动机与总览图：上排对比传统有监督重定位与零样本罕见病痛点，下排左展可解释路径放大镜、右绘十类医学实体弦连接知识图谱。",
        "summary_en": "Nature Medicine 4-panel overview contrasting conventional vs. zero-shot drug repurposing alongside TxGNN explainer and PrimeKG.",
        "design_takeaways": [
            "Nature Medicine 顶刊教科书级 Storytelling：(a) 先定科普概念 → (b) 灰底双卡并列『✓ 已有疗法 vs. ✗ 零获批疗法罕见病』立住研究痛点 → (c) 放大镜图标引出可解释机理解码器 → (d) 彩色束状知识图谱镇场数据规模！",
            "实线代表已知关联、点划线配橙红叉号框代表缺失机制，图例仅用两行就让非计算机背景的临床审稿人瞬间读懂零样本图学习。",
        ],
        "created_at": "2026-11-25T14:52:30Z",
    },
    {
        "external_id": "doi:10.1038/s41592-024-02303-9",
        "src_path": MEGA_VENUES / "theislab__cellrank" / "cand_1.png",
        "figure_label": "Fig. 1 (CellRank 2 Multiview Workflow)",
        "figure_type": "flowchart",
        "layout_topology": "top_to_bottom",
        "visual_styles": ["flat_card", "icon_rich", "minimal_line"],
        "source_category": "journal",
        "venue": "Nature Methods",
        "venue_year": 2024,
        "award_or_track": None,
        "paper_title": "CellRank 2: unified fate mapping in multiview single-cell data",
        "paper_authors": [" Philipp Weiler", "Marius Lange", "Michal Klein", "Dana Pe'er", "Fabian J. Theis"],
        "paper_url": "https://doi.org/10.1038/s41592-024-02303-9",
        "github_url": "https://github.com/theislab/cellrank",
        "license_code": "BSD-3-Clause",
        "access_tier": "open_hd",
        "quality_score": 10,
        "domains": ["Bioinformatics", "Single-Cell", "Markov Chains"],
        "caption": "Fig. 1: CellRank 2 modular framework mapping multiview biological priors (RNA velocity, pseudotime, developmental potential, real-time) through modality-specific kernels into GPCCA fate estimation.",
        "summary_zh": "Nature Methods 多视图单细胞命运推断决策流程图：顶排并列四类生物先验输入与 Yes/No 门控开关，经核矩阵 ⊕ 融合进入底部 GPCCA 估计器与四大下游分析卡片。",
        "summary_en": "Nature Methods modular decision workflow routing multiview single-cell priors via Yes/No kernel gates into GPCCA estimators.",
        "design_takeaways": [
            "工具包/方法学顶刊极佳范式：在四个并行输入分支上加入『Yes / No』胶囊开关汇入圆圈『⊕』，一句话讲清框架『任意模态可插拔融合』的工程灵活性。",
            "纯白干净背景上用高辨识度色相区分四大核模块（暖橙、翠绿、湖蓝、砖红），底部统一灰底圆角卡罗列四大终端分析功能。",
        ],
        "created_at": "2026-11-25T14:52:00Z",
    },
    {
        "external_id": "doi:10.1038/s41467-024-44824-z",
        "src_path": WAVE2_VENUES / "bowang-lab__MedSAM" / "cand_1.png",
        "figure_label": "Fig. 2 (MedSAM Architecture)",
        "figure_type": "architecture",
        "layout_topology": "left_to_right",
        "visual_styles": ["real_sample_embedded", "flat_card"],
        "source_category": "journal",
        "venue": "Nature Communications",
        "venue_year": 2024,
        "award_or_track": "Highly Cited",
        "paper_title": "Segment anything in medical images (MedSAM)",
        "paper_authors": ["Jun Ma", "Yuting He", "Feifei Li", "Lin Han", "Chenyu You", "Bo Wang"],
        "paper_url": "https://doi.org/10.1038/s41467-024-44824-z",
        "github_url": "https://github.com/bowang-lab/MedSAM",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "quality_score": 9,
        "domains": ["Medical Imaging", "Foundation Model", "CV"],
        "caption": "Architecture of MedSAM adapting vision foundation models to universal medical image segmentation via abdominal CT encoding, multi-organ bounding box prompt encoding, and mask decoding.",
        "summary_zh": "Nature Communications 高被引医学分割大模型架构图：左端腹部 CT 经暖杏色梯形编码器提取特征，与底部红绿蓝多器官检测框提示共同送入掩码解码器。",
        "summary_en": "Nature Communications MedSAM pipeline pairing warm-orange image encoding with color-coded bounding-box prompt decoding.",
        "design_takeaways": [
            "跨领域迁移类论文遵循『极简克制原则』：不堆砌已知 ViT 内部细节，而是把红、绿、蓝三色提示框从底部 Prompt 输入端一路对应到右侧分割掩码器官颜色，形成强烈的输入输出色彩绑定！",
            "梯形渐变色块直观隐喻空间下采样与高维语义压缩。",
        ],
        "created_at": "2026-11-25T14:51:30Z",
    },
    {
        "external_id": "doi:10.1038/s41551-020-00682-w:arch",
        "src_path": WAVE2_VENUES / "mahmoodlab__CLAM" / "cand_2.jpg",
        "figure_label": "Fig. 1b (CLAM Attention MIL Architecture)",
        "figure_type": "architecture",
        "layout_topology": "left_to_right",
        "visual_styles": ["real_sample_embedded", "flat_card", "tensor_math"],
        "source_category": "journal",
        "venue": "Nature Biomedical Engineering",
        "venue_year": 2021,
        "award_or_track": "Highly Cited",
        "paper_title": "Data-efficient and weakly supervised computational pathology on whole-slide images (CLAM)",
        "paper_authors": ["Ming Y. Lu", "Drew F. K. Williamson", "Tiffany Y. Chen", "Richard J. Chen", "Faisal Mahmood"],
        "paper_url": "https://doi.org/10.1038/s41551-020-00682-w",
        "github_url": "https://github.com/mahmoodlab/CLAM",
        "license_code": "GPL-3.0",
        "access_tier": "restricted_preview",
        "quality_score": 10,
        "domains": ["Computational Pathology", "Weakly Supervised MIL", "Biomedicine"],
        "caption": "Overview of CLAM weakly-supervised multiple instance learning: WSI patches pass through residual feature extractors and an attention backbone into n class-specific attention branches, paired with zoomed instance clustering and attention pooling.",
        "summary_zh": "Nature Biomedical Engineering 病理全切片多示例学习经典架构图：左侧中性灰立体张量块勾勒多类别注意力主干，右侧深绯红圆角母框展开正负证据聚类与加权池化机理。",
        "summary_en": "Nature Biomedical Engineering CLAM architecture pairing clean 3D gray MIL backbones with a crimson callout of instance clustering and attention pooling.",
        "design_takeaways": [
            "冷暖焦点控制典范：左侧通用 ResNet 与多分支骨架全部采用冷静的银灰立体块退后一步，仅将核心创新类别分支与右侧机理放大框用勃艮第红与青绿色高亮，视觉焦点一秒锁定！",
            "在注意力打分旁绘制蓝-白-红连续色阶条与正负病理切片对，直观解释弱监督高/低注意力物理含义。",
        ],
        "created_at": "2026-11-25T14:51:00Z",
    },
    {
        "external_id": "doi:10.1038/s41551-020-00682-w:flow",
        "src_path": WAVE2_VENUES / "mahmoodlab__CLAM" / "cand_1.jpg",
        "figure_label": "Fig. 1a (WSI Segmentation & Patching)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["real_sample_embedded", "minimal_line"],
        "source_category": "journal",
        "venue": "Nature Biomedical Engineering",
        "venue_year": 2021,
        "award_or_track": "Highly Cited",
        "paper_title": "Data-efficient and weakly supervised computational pathology on whole-slide images (CLAM — WSI Preprocessing)",
        "paper_authors": ["Ming Y. Lu", "Drew F. K. Williamson", "Faisal Mahmood"],
        "paper_url": "https://doi.org/10.1038/s41551-020-00682-w",
        "github_url": "https://github.com/mahmoodlab/CLAM",
        "license_code": "GPL-3.0",
        "access_tier": "restricted_preview",
        "quality_score": 9,
        "domains": ["Computational Pathology", "Data Pipeline", "CV"],
        "caption": "Whole-slide image preprocessing pipeline showing automated foreground tissue boundary & hole contour detection, multi-scale foreground grid tiling, and stacked patch serialization into HDF5.",
        "summary_zh": "Nature Biomedical Engineering 超高分辨率病理切片预处理流水线：从毫米级组织轮廓分割、空洞剔除、网格切块逐级局部放大到三维切片堆叠入库。",
        "summary_en": "Progressive zoom-in data preprocessing pipeline from whole-slide tissue contour segmentation to foreground tiling and HDF5 stacking.",
        "design_takeaways": [
            "大规模数据工程流程图技巧：用连续四帧『全局 → 局部黑框放大 → 粗网格 → 剔除空白孔洞的细网格』真实样本演进代替枯燥文字框，右侧一个大花括号归并成三维切片栈，极具说服力。",
        ],
        "created_at": "2026-11-25T14:50:40Z",
    },
    {
        "external_id": "arxiv:2203.13278:arch",
        "src_path": MEGA_VENUES / "cszn__SCUNet" / "cand_2.png",
        "figure_label": "Fig. 1 (SCUNet Architecture)",
        "figure_type": "architecture",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "tensor_math"],
        "source_category": "journal",
        "venue": "IEEE TPAMI",
        "venue_year": 2023,
        "award_or_track": "Highly Cited",
        "paper_title": "Practical Blind Image Denoising via Swin-Conv-UNet and Data Synthesis (SCUNet)",
        "paper_authors": ["Kai Zhang", "Yawei Li", "Jingyun Liang", "Jiezhang Cao", "Yulun Zhang", "Hao Tang", "Radu Timofte", "Luc Van Gool"],
        "paper_url": "https://arxiv.org/abs/2203.13278",
        "github_url": "https://github.com/cszn/SCUNet",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "quality_score": 9,
        "domains": ["Image Restoration", "Hybrid CNN-Transformer", "CV"],
        "caption": "Architecture of Swin-Conv-UNet (SCUNet) featuring multi-scale U-Net skip connections on the left and a zoomed dashed callout of the dual-path Swin-Conv (SC) Block splitting 1x1 Conv features between Swin-T and RConv.",
        "summary_zh": "盲去噪代表作 SCUNet 双栏对称框架图：左侧以柔和彩色立柱绘制四尺度 U-Net 编解码器与图例，右侧虚线框精细拆解通道对半切分的 Swin-Conv 混合模块。",
        "summary_en": "SCUNet hybrid U-Net diagram pairing multi-scale color-coded encoder-decoder bars with a zoomed channel-split Swin-Conv block.",
        "design_takeaways": [
            "绘制 U-Net 变体最清爽的『左骨架 + 右核心算子 + 左下图例』黄金三角布局：左半图用高度递减、宽度递增的竖条精确表达分辨率减半而通道翻倍（64 → 128 → 256 → 512）！",
            "在右侧混合模块中用双向Split/Concat弧线对称排布局部卷积流（RConv）与非局部窗口注意力流（Swin Block），对偶美学极佳。",
        ],
        "created_at": "2026-11-25T14:50:20Z",
    },
    {
        "external_id": "arxiv:2203.13278:flow",
        "src_path": MEGA_VENUES / "cszn__SCUNet" / "cand_1.png",
        "figure_label": "Fig. 2 (Shuffled Noise Synthesis Flowchart)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["real_sample_embedded", "flat_card"],
        "source_category": "journal",
        "venue": "IEEE TPAMI",
        "venue_year": 2023,
        "award_or_track": None,
        "paper_title": "Practical Blind Image Denoising via Swin-Conv-UNet and Data Synthesis (Noise Pipeline)",
        "paper_authors": ["Kai Zhang", "Yawei Li", "Jingyun Liang", "Luc Van Gool"],
        "paper_url": "https://arxiv.org/abs/2203.13278",
        "github_url": "https://github.com/cszn/SCUNet",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "quality_score": 9,
        "domains": ["Data Synthesis", "Image Restoration", "CV"],
        "caption": "Schematic pipeline of the practical blind noise synthesis model combining random-shuffled Poisson/Gaussian/Speckle corruptions, double-degradation resizing, and JPEG compression.",
        "summary_zh": "盲图像退化数据合成流程图：用随机重排虚线框包络高斯、泊松、散斑与相机 ISP 链路，首尾嵌入高清原图与真实感合成噪声块对比。",
        "summary_en": "Data degradation synthesis flowchart illustrating random-shuffled noise modules, ISP stages, and clean-to-noisy patch pairs.",
        "design_takeaways": [
            "如何画『随机顺序执行（Random Shuffle）』的数据增广管线？在并列算子外加一层浅色虚线母框并标注随机重排箭头，比画成死板的固定顺序链更准确严谨。",
        ],
        "created_at": "2026-11-25T14:50:00Z",
    },

    # ==================== Latest 2025 SOTA Top Conferences ====================
    {
        "external_id": "arxiv:2408.00714",
        "src_path": MEGA_VENUES / "facebookresearch__sam2" / "cand_1.png",
        "figure_label": "Figure 2 (SAM 2 Streaming Memory Architecture)",
        "figure_type": "architecture",
        "layout_topology": "cyclic_iterative",
        "visual_styles": ["real_sample_embedded", "flat_card", "minimal_line"],
        "source_category": "conference",
        "venue": "ICLR",
        "venue_year": 2025,
        "award_or_track": "Spotlight",
        "paper_title": "SAM 2: Segment Anything in Images and Videos",
        "paper_authors": ["Nikhila Ravi", "Valentin Gabeur", "Yuan-Ting Hu", " Ronghang Hu", "Piotr Dollár", "Christoph Feichtenhofer"],
        "paper_url": "https://arxiv.org/abs/2408.00714",
        "github_url": "https://github.com/facebookresearch/sam2",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "quality_score": 10,
        "domains": ["CV", "Video Segmentation", "Foundation Model"],
        "caption": "SAM 2 streaming video & image architecture: stacked temporal frames pass through image encoder, memory attention conditioned on past memory bank predictions, promptable mask decoder, and memory encoder feedback.",
        "summary_zh": "ICLR 2025 Spotlight（Meta SAM 2）流式记忆架构图：半透明叠影卡片细腻表达时间轴帧序列，顶部多条灰度渐变回环箭头将末端 Memory Bank 优雅引回前端 Memory Attention。",
        "summary_en": "ICLR 2025 SAM 2 streaming architecture using translucent temporal frame stacks and overhead fading recurrent memory arcs.",
        "design_takeaways": [
            "FAIR（Meta AI）标志性的顶级极简美学：用『由深到浅的半透明层叠色块 + 左下角斜向 time 轴』瞬间在 2D 平面构建出时序流（Streaming）立体纵深感！",
            "多帧历史记忆回传采用『近帧深灰、远帧浅灰』的四条平行圆角折线从顶部跨越回传，既不穿过主体模块造成交叉混乱，又视觉化表达了时序衰减记忆机制。",
        ],
        "created_at": "2026-11-25T14:49:40Z",
    },
    {
        "external_id": "arxiv:2502.13923",
        "src_path": MEGA_VENUES / "QwenLM__Qwen2.5-VL" / "cand_1.jpg",
        "figure_label": "Figure 1 (Native-Resolution ViT & DeepStack MoE)",
        "figure_type": "architecture",
        "layout_topology": "top_to_bottom",
        "visual_styles": ["real_sample_embedded", "flat_card", "tensor_math"],
        "source_category": "conference",
        "venue": "CVPR",
        "venue_year": 2025,
        "award_or_track": None,
        "paper_title": "Qwen3-VL / Qwen2.5-VL: Native-Resolution Vision Encoder with DeepStack Multi-Layer Token Injection",
        "paper_authors": ["Shuai Bai", "Keqin Chen", "Xuejing Liu", "Jialin Wang", "Junyang Lin"],
        "paper_url": "https://arxiv.org/abs/2502.13923",
        "github_url": "https://github.com/QwenLM/Qwen2.5-VL",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "quality_score": 10,
        "domains": ["Multimodal LLM", "Native Resolution ViT", "Video Understanding"],
        "caption": "Multimodal architecture handling arbitrary native-resolution images (1248x9376 long document, 256x32 formula strip) and timestamp-interleaved video frames via Vision Encoder, DeepStack multi-layer injection, and Dense/MoE Decoder.",
        "summary_zh": "阿里通义多模态大模型架构图：底排直观标出超长网页、窄条公式与 8 秒视频帧的真实像素宽高，中层显式画出不同视觉输入对应的动态 Token 序列长度与右侧 DeepStack 跨层注入。",
        "summary_en": "Qwen-VL architecture illustrating arbitrary-aspect-ratio native inputs, variable token spans, timestamped video tokens, and DeepStack injection.",
        "design_takeaways": [
            "多模态大模型如何画活『动态原生分辨率（Native Resolution）』？直接在底部摆出极端宽高比真实例子（9376px 超长截图 → 11427 tokens vs. 32px 公式窄条 → 8 tokens），一眼看懂动态分块价值！",
            "右侧用虚线红框拉出 DeepStack 子结构，展示多层视觉特征逐级注入 LLM Block 1~N 的跨层连接细节。",
        ],
        "created_at": "2026-11-25T14:49:20Z",
    },
    {
        "external_id": "arxiv:2412.03603:pipe",
        "src_path": MEGA_VENUES / "Tencent__HunyuanVideo" / "cand_1.png",
        "figure_label": "Figure 2 (HunyuanVideo Overall Framework)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "isometric_3d"],
        "source_category": "conference",
        "venue": "CVPR",
        "venue_year": 2025,
        "award_or_track": None,
        "paper_title": "HunyuanVideo: A Systematic Framework For Large Video Generative Models",
        "paper_authors": ["Weijie Kong", "Qi Tian", "Zijian Zhang", "Rox Min", " Zuozhuo Dai", "Caesar Zhong"],
        "paper_url": "https://arxiv.org/abs/2412.03603",
        "github_url": "https://github.com/Tencent/HunyuanVideo",
        "license_code": "Tencent-Hunyuan",
        "access_tier": "restricted_preview",
        "quality_score": 9,
        "domains": ["Video Generation", "3D VAE", "Diffusion Transformer"],
        "caption": "Systematic framework of HunyuanVideo coupling 3D Causal VAE spatiotemporal compression, MLLM + CLIP text conditioning, and Dual-to-Single Stream Diffusion Transformer backbone.",
        "summary_zh": "CVPR 2025 混元视频生成大模型总体管线图：将时空 3D VAE 潜空间压缩、多模态大语言模型条件编码与流匹配扩散主干浓缩为极度清爽的三段式架构。",
        "summary_en": "CVPR 2025 HunyuanVideo end-to-end generative framework linking 3D Causal VAE, MLLM text conditioning, and flow-matching DiT.",
        "design_takeaways": [
            "系统级大模型报告的总览图切忌把所有算子挤在一张图里：先用一张高留白宏观架构交代三大子系统接口关系，再在紧随其后的 Figure 3/4 分别放大主干网络与文本编码器。",
        ],
        "created_at": "2026-11-25T14:49:00Z",
    },
    {
        "external_id": "arxiv:2412.03603:arch",
        "src_path": MEGA_VENUES / "Tencent__HunyuanVideo" / "cand_2.png",
        "figure_label": "Figure 3 (Dual-to-Single Stream MMDiT)",
        "figure_type": "architecture",
        "layout_topology": "top_to_bottom",
        "visual_styles": ["flat_card", "tensor_math"],
        "source_category": "conference",
        "venue": "CVPR",
        "venue_year": 2025,
        "award_or_track": None,
        "paper_title": "HunyuanVideo: Dual-stream to Single-stream Diffusion Transformer Backbone",
        "paper_authors": ["Weijie Kong", "Qi Tian", "Zijian Zhang", "Caesar Zhong"],
        "paper_url": "https://arxiv.org/abs/2412.03603",
        "github_url": "https://github.com/Tencent/HunyuanVideo",
        "license_code": "Tencent-Hunyuan",
        "access_tier": "restricted_preview",
        "quality_score": 10,
        "domains": ["Diffusion Transformer", "Video Generation", "Multimodal"],
        "caption": "Dual-stream to Single-stream Diffusion Transformer design processing video latents and MLLM text tokens independently with Full Attention before concatenating into N2 single-stream MMDiT blocks.",
        "summary_zh": "CVPR 2025 双流转单流扩散 Transformer（MMDiT）模型架构图：下层双分支独立调制视频与文本模态，上层拼接进入单流全注意力块直至线性解码输出。",
        "summary_en": "Clean pastel Diffusion Transformer architecture transitioning from dual-modality streams to concatenated single-stream blocks.",
        "design_takeaways": [
            "处理多模态融合（早期独立处理 → 中后期深层拼接融合）的标准拓扑：下半区左右对称并排两条支路（× N1），中间汇流节点后收束为单主干通道（× N2），结构演进一目了然。",
        ],
        "created_at": "2026-11-25T14:48:40Z",
    },
    {
        "external_id": "arxiv:2412.03603:module",
        "src_path": MEGA_VENUES / "Tencent__HunyuanVideo" / "cand_3.png",
        "figure_label": "Figure 4 (T5 Bidirectional vs. MLLM + Refiner)",
        "figure_type": "module",
        "layout_topology": "dual_branch_compare",
        "visual_styles": ["flat_card", "minimal_line"],
        "source_category": "conference",
        "venue": "CVPR",
        "venue_year": 2025,
        "award_or_track": None,
        "paper_title": "HunyuanVideo: Causal MLLM Text Encoder with Bidirectional Token Refiner",
        "paper_authors": ["Weijie Kong", "Qi Tian", "Zijian Zhang"],
        "paper_url": "https://arxiv.org/abs/2412.03603",
        "github_url": "https://github.com/Tencent/HunyuanVideo",
        "license_code": "Tencent-Hunyuan",
        "access_tier": "restricted_preview",
        "quality_score": 9,
        "domains": ["Multimodal Conditioning", "Attention Mechanism", "Video Generation"],
        "caption": "Comparison between conventional T5-XXL bidirectional text encoding (left) and HunyuanVideo's MLLM causal attention augmented with System/User instruction templates and a lightweight Bidirectional Refiner (right).",
        "summary_zh": "注意力机制对比子模块图：中轴黑虚线左右对照 T5 全连接双向注意力图与 MLLM 下三角因果注意力图，并用薄荷绿 Refiner 补齐双向语义交互。",
        "summary_en": " Crisp pastel module comparison contrasting T5 full bipartite attention graph against MLLM causal attention plus Bidirectional Refiner.",
        "design_takeaways": [
            "讲解『为什么需要在因果 LLM 后面接一个双向 Refiner』时，直接在紫色框内部画出一个 4×4 二部图连线对比（左全连接网格 vs. 右单向三角连线），无需一行数学公式就能瞬间讲透注意力掩码差异！",
        ],
        "created_at": "2026-11-25T14:48:20Z",
    },
    {
        "external_id": "arxiv:2503.20314",
        "src_path": WAVE2_VENUES / "Wan-Video__Wan2.1" / "cand_1.jpg",
        "figure_label": "Figure 3 (Multi-Stage Data Curation Sankey)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "minimal_line"],
        "source_category": "conference",
        "venue": "CVPR",
        "venue_year": 2025,
        "award_or_track": None,
        "paper_title": "Wan: Open and Advanced Large-Scale Video Generative Models (Data Filtering Pipeline)",
        "paper_authors": ["Team Wan", "Alibaba Tongyi Lab"],
        "paper_url": "https://arxiv.org/abs/2503.20314",
        "github_url": "https://github.com/Wan-Video/Wan2.1",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "quality_score": 9,
        "domains": ["Data Engineering", "Video Foundation Model", "Pre-training"],
        "caption": "Multi-stage progressive data filtering and curriculum training Sankey flowchart tracking raw Image/Video/Textual pools across 192P, 480P, 720P, and SFT quality/motion/visual filters.",
        "summary_zh": "2025 大模型预训练数据清洗桑基流程图（Wan2.1）：用珊瑚粉→天蓝→薄荷绿→浅紫→翠绿五阶渐变桑基流带展示多分辨率数据留存与淘汰去向。",
        "summary_en": "Pastel Sankey data-curation flowchart visualizing multi-stage 192P/480P/720P resolution and quality filtering in Wan2.1.",
        "design_takeaways": [
            "大模型/数据科学/美赛 C 题展示『多轮数据清洗与样本筛选漏斗』的高阶替代方案：用桑基图（Sankey Diagram）灰色分流带表示每一步被剔除的噪声数据、彩色主流带表示晋级下一阶段训练的数据，信息密度远超普通箭头框图！",
        ],
        "created_at": "2026-11-25T14:48:00Z",
    },
    {
        "external_id": "arxiv:2501.06713",
        "src_path": MEGA_VENUES / "HKUDS__MiniRAG" / "cand_2.jpg",
        "figure_label": "Figure 2 (MiniRAG Topology Workflow)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["icon_rich", "flat_card"],
        "source_category": "conference",
        "venue": "ACL",
        "venue_year": 2025,
        "award_or_track": None,
        "paper_title": "MiniRAG: Towards Extremely Simple Retrieval-Augmented Generation",
        "paper_authors": ["Tianyu Fan", "Jingyuan Wang", "Xubin Ren", "Chao Huang"],
        "paper_url": "https://arxiv.org/abs/2501.06713",
        "github_url": "https://github.com/HKUDS/MiniRAG",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "quality_score": 9,
        "domains": ["NLP", "Graph RAG", "Small Language Models"],
        "caption": "Three-stage architecture of MiniRAG: Semantic-Aware Heterogeneous Graph Indexing, Lightweight Topology-Enhanced Graph Retrieval via query-guided path discovery, and Graph-based Generation.",
        "summary_zh": "ACL 2025 轻量级图检索增强（MiniRAG）三栏式工作流图：按『异构图索引 → 拓扑路径检索 → 推理生成』三列灰底圆角卡展开，底部辅以紧凑节点边类型图例。",
        "summary_en": "ACL 2025 3-column Graph-RAG workflow progressing from heterogeneous indexing to topology-enhanced path retrieval and SLM generation.",
        "design_takeaways": [
            "NLP/RAG 论文最稳健的『三幕剧（Indexing → Retrieval → Generation）』等高三栏卡片构图：每栏顶部统一深灰标题条，底部通栏放置节点/边符号图例（Entity / Chunk / Query-matched），版面整洁有序。",
        ],
        "created_at": "2026-11-25T14:47:40Z",
    },

    # ==================== 2020 - 2024 Classic & SOTA Top Conferences ====================
    {
        "external_id": "arxiv:2405.14831",
        "src_path": WAVE2_VENUES / "OSU-NLP-Group__HippoRAG" / "cand_3.png",
        "figure_label": "Figure 2 (HippoRAG Indexing & PPR Retrieval)",
        "figure_type": "flowchart",
        "layout_topology": "top_to_bottom",
        "visual_styles": ["minimal_line", "icon_rich", "flat_card"],
        "source_category": "conference",
        "venue": "NeurIPS",
        "venue_year": 2024,
        "award_or_track": None,
        "paper_title": "HippoRAG: Neurobiologically Inspired Long-Term Memory for Large Language Models",
        "paper_authors": ["Bernal Jiménez Gutiérrez", "Yiheng Shu", "Yu Gu", "Michihiro Yasunaga", "Yu Su"],
        "paper_url": "https://arxiv.org/abs/2405.14831",
        "github_url": "https://github.com/OSU-NLP-Group/HippoRAG",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "quality_score": 10,
        "domains": ["NLP", "Long-Term Memory", "Knowledge Graph"],
        "caption": "HippoRAG two-phase pipeline: Offline Indexing (1 OpenIE, 2 Synonym detection, 3 Dense-sparse integration) above dashed separator, and Online Retrieval & QA (Personalized PageRank over phrase/passage nodes) below.",
        "summary_zh": "NeurIPS 2024 类海马体长期记忆 RAG 流程图：一条水平粗虚线清晰切分『离线建图（蓝标 ①~③）』与『在线检索问答（绿标 ①~⑤）』，同心双环直观表达短语层与段落层异构图耦合。",
        "summary_en": "NeurIPS 2024 HippoRAG two-tier workflow separating blue-numbered Offline Indexing from green-numbered Online PPR Retrieval.",
        "design_takeaways": [
            "带编号步骤图的极佳排布法：箭头上方只放干净的蓝/绿实心数字圆标（①②③），将对应的文字解释集中对齐排在右侧列表区，彻底避免箭头上方塞满长英文导致折行拥挤！",
            "同心内外双色圆盘（内圈淡紫装 Phrase Node、外环暖杏装 Passage Node）极具几何美感地表达了稠密-稀疏双层图融合。",
        ],
        "created_at": "2026-11-25T14:47:20Z",
    },
    {
        "external_id": "arxiv:2401.10166:arch",
        "src_path": WAVE2_VENUES / "MzeroMiko__VMamba" / "cand_1.png",
        "figure_label": "Figure 2 (VMamba Architecture & Block Evolution)",
        "figure_type": "architecture",
        "layout_topology": "multi_panel_grid",
        "visual_styles": ["flat_card", "tensor_math"],
        "source_category": "conference",
        "venue": "NeurIPS",
        "venue_year": 2024,
        "award_or_track": "Highly Cited",
        "paper_title": "VMamba: Visual State Space Model",
        "paper_authors": ["Yue Liu", "Yunjie Tian", "Yuzhong Zhao", "Hongtian Yu", "Qixiang Ye", " Yunfan Liu"],
        "paper_url": "https://arxiv.org/abs/2401.10166",
        "github_url": "https://github.com/MzeroMiko/VMamba",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "quality_score": 10,
        "domains": ["CV", "State Space Model (Mamba)", "Backbone"],
        "caption": "Overview of VMamba: (a) 4-stage hierarchical visual state space architecture, (b)-(d) architectural evolution from Mamba Block to Vanilla VSS and streamlined VSS Block, and (e) step-by-step accuracy/GFLOPs/throughput waterfall.",
        "summary_zh": "NeurIPS 2024 高被引视觉状态空间模型（VMamba）全景图：左上展示四阶段分层主干，左下三列并排演进拆解红框剔除乘法支路的算子演化，右栏配逐步消融精度-吞吐量阶梯图。",
        "summary_en": "NeurIPS 2024 VMamba composite figure uniting 4-stage backbone, Mamba-to-VSS block evolution, and step-by-step ablation waterfall.",
        "design_takeaways": [
            "改进基础架构（Backbone Evolution）论文的神级组合拳：在左下角并排画出『原版 Mamba Block → 过渡版 Vanilla VSS（用红虚线框圈出待精简的 Multiplicative Branch）→ 最终版 VSS Block』，再在右边紧跟每改一步对应的精度与吞吐量跃升，审稿人根本无法质疑每个改动组件的必要性！",
        ],
        "created_at": "2026-11-25T14:47:00Z",
    },
    {
        "external_id": "arxiv:2401.10166:ss2d",
        "src_path": WAVE2_VENUES / "MzeroMiko__VMamba" / "cand_2.png",
        "figure_label": "Figure 1 (Self-Attention vs. 2D-Selective-Scan)",
        "figure_type": "module",
        "layout_topology": "dual_branch_compare",
        "visual_styles": ["real_sample_embedded", "minimal_line"],
        "source_category": "conference",
        "venue": "NeurIPS",
        "venue_year": 2024,
        "award_or_track": "Highly Cited",
        "paper_title": "VMamba: 2D-Selective-Scan (SS2D) Cross-Scan Mechanism",
        "paper_authors": ["Yue Liu", "Yunjie Tian", "Qixiang Ye", "Yunfan Liu"],
        "paper_url": "https://arxiv.org/abs/2401.10166",
        "github_url": "https://github.com/MzeroMiko/VMamba",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "quality_score": 10,
        "domains": ["CV", "State Space Model (Mamba)", "Operator Design"],
        "caption": "Comparison of receptive field traversal between (a) quadratic global Self-Attention and (b) VMamba's linear-complexity 4-way 2D-Selective-Scan (SS2D) merging horizontal and vertical bidirectional scans.",
        "summary_zh": "VMamba 核心算子 2D 选择性扫描（SS2D）对比图：以 5×5 图像块网格为底板，高亮中心红框 Patch，直观对比自注意力全向黄箭头与天蓝/琥珀橙四向蛇形扫描路径叠加。",
        "summary_en": "Iconic 5x5 patch grid comparison contrasting omnidirectional self-attention arrows against cyan/amber 4-way 2D-Selective-Scan trajectories.",
        "design_takeaways": [
            "视觉算子（Attention / SSM / Deformable Conv）必学技法：把一张真实图片切分成 5×5 半透明变暗的 Patch 网格，唯独将正中央目标块保持 100% 亮度和醒目红框，再用冷暖两色实虚箭头画出四个方向的扫描合并路径，直观度满分！",
        ],
        "created_at": "2026-11-25T14:46:40Z",
    },
    {
        "external_id": "arxiv:2304.02643",
        "src_path": MEGA_VENUES / "facebookresearch__segment-anything" / "cand_2.png",
        "figure_label": "Figure 4 (Segment Anything Model Architecture)",
        "figure_type": "architecture",
        "layout_topology": "left_to_right",
        "visual_styles": ["real_sample_embedded", "flat_card", "minimal_line"],
        "source_category": "conference",
        "venue": "ICCV",
        "venue_year": 2023,
        "award_or_track": "Best Paper Honorable",
        "paper_title": "Segment Anything (SAM)",
        "paper_authors": ["Alexander Kirillov", "Eric Mintun", "Nikhila Ravi", "Hanzi Mao", "Ross Girshick"],
        "paper_url": "https://arxiv.org/abs/2304.02643",
        "github_url": "https://github.com/facebookresearch/segment-anything",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "quality_score": 10,
        "domains": ["CV", "Promptable Segmentation", "Foundation Model"],
        "caption": "Segment Anything Model (SAM) overview: heavyweight image encoder produces image embedding queried in real time by sparse (points, box, text) and dense (mask) prompt encoders into a lightweight ambiguity-aware mask decoder.",
        "summary_zh": "ICCV 2023 里程碑论文 SAM 极简总架构图：马卡龙绿、天蓝、薰衣草紫与暖杏四块零边框圆角几何体勾勒图像编码、多模态提示编码与多粒度掩码输出。",
        "summary_en": "ICCV 2023 iconic SAM diagram using borderless pastel trapezoids and rounded blocks for promptable multi-mask segmentation.",
        "design_takeaways": [
            "近三年被模仿次数最多的极简配色模板：彻底取消黑色描边（Zero-stroke），纯靠高明度薄荷绿、婴儿蓝、丁香紫、杏仁黄柔和色块在纯白背景上建立清新空气感，右侧并列展示同一点击提示下的三级歧义消解掩码与 IoU 分数。",
        ],
        "created_at": "2026-11-25T14:46:20Z",
    },
    {
        "external_id": "arxiv:2211.14730",
        "src_path": MEGA_VENUES / "yuqinie98__PatchTST" / "cand_1.png",
        "figure_label": "Figure 1 (PatchTST Architecture)",
        "figure_type": "architecture",
        "layout_topology": "multi_panel_grid",
        "visual_styles": ["flat_card", "tensor_math"],
        "source_category": "conference",
        "venue": "ICLR",
        "venue_year": 2023,
        "award_or_track": "Highly Cited",
        "paper_title": "A Time Series is Worth 64 Words: Long-term Forecasting with Transformers (PatchTST)",
        "paper_authors": ["Yuqi Nie", "Nam H. Nguyen", "Phanwadee Sinthong", "Jayant Kalagnanam"],
        "paper_url": "https://arxiv.org/abs/2211.14730",
        "github_url": "https://github.com/yuqinie98/PatchTST",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "quality_score": 9,
        "domains": ["Time-Series", "Transformer", "Self-Supervised Learning"],
        "caption": "PatchTST overview: (a) multivariate channel-independence and forward patching workflow, alongside (b) supervised forecasting and (c) self-supervised masked patch reconstruction Transformer backbones.",
        "summary_zh": "ICLR 2023 时序经典 PatchTST 模型架构图：左列拆解多变量通道独立切分与滑动窗口分块，右列上下对照有监督长程预测头与自监督零值掩码重建机制。",
        "summary_en": "ICLR 2023 PatchTST diagram pairing channel-independent patching on the left with supervised and masked self-supervised Transformer variants on the right.",
        "design_takeaways": [
            "时序与信号处理论文标准构图：用红蓝绿三层错位叠放的一维波形卡片直观呈现『多变量序列拆分为独立单通道输入共享权重 Transformer』，避免抽象符号让人产生多通道混合误解。",
        ],
        "created_at": "2026-11-25T14:46:00Z",
    },
    {
        "external_id": "arxiv:2111.09881",
        "src_path": WAVE2_VENUES / "swz30__Restormer" / "cand_1.png",
        "figure_label": "Figure 2 (Restormer Architecture & MDTA/GDFN)",
        "figure_type": "architecture",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "tensor_math", "real_sample_embedded"],
        "source_category": "conference",
        "venue": "CVPR",
        "venue_year": 2022,
        "award_or_track": "Oral",
        "paper_title": "Restormer: Efficient Transformer for High-Resolution Image Restoration",
        "paper_authors": ["Syed Waqas Zamir", "Aditya Arora", "Salman Khan", "Munawar Hayat", "Fahad Shahbaz Khan", "Ming-Hsuan Yang"],
        "paper_url": "https://arxiv.org/abs/2111.09881",
        "github_url": "https://github.com/swz30/Restormer",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "quality_score": 10,
        "domains": ["Image Restoration", "Efficient Transformer", "CV"],
        "caption": "Overall pipeline of Restormer multi-scale hierarchical encoder-decoder with full operator legend (left), and zoomed micro-architectures of (a) Multi-Dconv Head Transposed Attention (MDTA) and (b) Gated-Dconv Feed-Forward Network (GDFN) (right).",
        "summary_zh": "CVPR 2022 Oral 图像复原神图 Restormer：左半部构建四层 U 型 Transformer 主干并在左下角配备完整算子符号图例框，右半部用淡蓝与暖黄锥形投影展开转置通道注意力与门控前馈模块。",
        "summary_en": "CVPR 2022 Oral Restormer master diagram featuring a U-shaped hierarchy, comprehensive symbol legend, and cone-projected MDTA & GDFN callouts.",
        "design_takeaways": [
            "复杂底层视觉（Low-level CV）架构图天花板：左下角专门开辟一个边框工整的『算子符号速查表（Downsample / Upsample / Concatenation / Reshape / GELU）』，使主图内部彻底告别繁琐文字标注，只留干净利落的圆形算子与红色通道张量维度 Ĉ×Ĉ！",
            "从主图 GDFN 与 MDTA 两个小色块向右拉出两束浅蓝、浅黄半透明梯形投影光束衔接放大子图，空间指代感极强。",
        ],
        "created_at": "2026-11-25T14:45:40Z",
    },
    {
        "external_id": "arxiv:2111.06377",
        "src_path": MEGA_VENUES / "facebookresearch__mae" / "cand_1.png",
        "figure_label": "Figure 1 (Masked Autoencoder MAE)",
        "figure_type": "architecture",
        "layout_topology": "left_to_right",
        "visual_styles": ["real_sample_embedded", "flat_card", "minimal_line"],
        "source_category": "conference",
        "venue": "CVPR",
        "venue_year": 2022,
        "award_or_track": "Oral",
        "paper_title": "Masked Autoencoders Are Scalable Vision Learners (MAE)",
        "paper_authors": ["Kaiming He", "Xinlei Chen", "Saining Xie", "Yanghao Li", "Piotr Dollár", "Ross Girshick"],
        "paper_url": "https://arxiv.org/abs/2111.06377",
        "github_url": "https://github.com/facebookresearch/mae",
        "license_code": "CC-BY-NC-4.0",
        "access_tier": "restricted_preview",
        "quality_score": 10,
        "domains": ["Self-Supervised Vision", "Masked Modeling", "CV"],
        "caption": "Kaiming He's asymmetric Masked Autoencoder (MAE) architecture: a high proportion (75%) of patches are masked out so the large encoder operates solely on visible patches, while mask tokens are inserted before the lightweight pixel decoder.",
        "summary_zh": "何恺明团队 CVPR 2022 Oral（MAE）极简主义封神作：仅凭编码器与解码器悬殊的高矮面积差、蓝灰双色 Token 小方块及高掩码网格图，零公式讲透『非对称自编码器』核心洞见。",
        "summary_en": "Kaiming He's minimalist CVPR 2022 Oral MAE diagram conveying asymmetric encoder-decoder capacity purely via block proportions and gray mask tokens.",
        "design_takeaways": [
            "学术绘图『少即是多（Less is More）』最高境界：用高瘦珊瑚粉矩形画大模型编码器（只吃少量未掩码 Patch）、用扁矮浅蓝矩形画轻量级解码器（补入灰色 Mask Token 后重建全图），几何比例本身就是核心论点！",
        ],
        "created_at": "2026-11-25T14:45:20Z",
    },
    {
        "external_id": "arxiv:2103.00020",
        "src_path": MEGA_VENUES / "openai__CLIP" / "cand_1.png",
        "figure_label": "Figure 1 (CLIP Contrastive Pre-training & Zero-Shot)",
        "figure_type": "architecture",
        "layout_topology": "dual_branch_compare",
        "visual_styles": ["real_sample_embedded", "flat_card", "tensor_math"],
        "source_category": "conference",
        "venue": "ICML",
        "venue_year": 2021,
        "award_or_track": "Highly Cited",
        "paper_title": "Learning Transferable Visual Models From Natural Language Supervision (CLIP)",
        "paper_authors": ["Alec Radford", "Jong Wook Kim", "Chris Hallacy", "Aditya Ramesh", "Ilya Sutskever"],
        "paper_url": "https://arxiv.org/abs/2103.00020",
        "github_url": "https://github.com/openai/CLIP",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "quality_score": 10,
        "domains": ["Vision-Language", "Contrastive Learning", "Zero-Shot"],
        "caption": "Overview of OpenAI CLIP: (1) Contrastive pre-training aligning N×N image-text cosine similarity diagonal elements, (2) creating zero-shot dataset classifiers from label prompt templates, and (3) zero-shot prediction.",
        "summary_zh": "OpenAI 多模态开山之作 CLIP 经典架构图：左侧以对角线高亮的 N×N 内积矩阵诠释图文对比预训练，右侧双步拆解提示词模板构建零样本分类器全过程。",
        "summary_en": "OpenAI CLIP classic 3-step diagram pairing an N×N diagonal similarity matrix for contrastive pre-training with prompt-based zero-shot classification.",
        "design_takeaways": [
            "所有对比学习（Contrastive Learning）论文的母本构图：把 Text的特征向量横排在上、Image 的特征向量竖排在左，中间正交交汇出一个 N×N 相似度方阵，对角线正样本涂亮蓝底色（I₁·T₁ ... I_N·T_N），矩阵代数关系瞬间跃然纸上！",
        ],
        "created_at": "2026-11-25T14:45:00Z",
    },
    {
        "external_id": "arxiv:2005.12872",
        "src_path": WAVE2_VENUES / "facebookresearch__detr" / "cand_1.png",
        "figure_label": "Figure 1 (DETR Bipartite Matching Pipeline)",
        "figure_type": "architecture",
        "layout_topology": "left_to_right",
        "visual_styles": ["real_sample_embedded", "minimal_line"],
        "source_category": "conference",
        "venue": "ECCV",
        "venue_year": 2020,
        "award_or_track": "Oral Classic",
        "paper_title": "End-to-End Object Detection with Transformers (DETR)",
        "paper_authors": ["Nicolas Carion", "Francisco Massa", "Gabriel Synnaeve", "Nicolas Usunier", "Alexander Kirillov", "Sergey Zagoruyko"],
        "paper_url": "https://arxiv.org/abs/2005.12872",
        "github_url": "https://github.com/facebookresearch/detr",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "quality_score": 10,
        "domains": ["Object Detection", "Vision Transformer", "Bipartite Matching"],
        "caption": "DETR end-to-end object detection pipeline: CNN image features enter a Transformer encoder-decoder to directly emit a fixed set of box predictions matched uniquely to ground truth or 'no object (∅)' via Hungarian bipartite loss.",
        "summary_zh": "ECCV Oral 经典之作 DETR 首页概念架构图：极简黑白线框搭配高饱和红蓝黄绿预测小方块，右侧双轨连线直观演示匈牙利二分图匹配与空背景类（∅）分配。",
        "summary_en": "ECCV Oral classic DETR conceptual pipeline illustrating set-based Transformer box predictions and Hungarian bipartite matching to ground truth and ∅.",
        "design_takeaways": [
            "论文第一页右上角 Teaser / Pipeline 经典范本：主干 CNN 与 Transformer 全部留白不涂色，把所有色彩预算全留给右侧预测集合里的 6 个彩色小方格及其在海鸥原图上对应的同色检测框与二分匹配双实线，视觉叙事锋利无比！",
        ],
        "created_at": "2026-11-25T14:44:40Z",
    },
]


def main() -> None:
    spotless_2500759 = _prepare_clean_2500759()
    for item in CURATED_ITEMS:
        if item["external_id"] == "mcm:2025:2500759":
            item["src_path"] = spotless_2500759

    existing = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    kept = [e for e in existing if e.get("external_id") not in REMOVE_EXTERNAL_IDS]
    removed_count = len(existing) - len(kept)
    existing_by_ext = {e["external_id"]: e for e in kept}

    added = 0
    for spec in CURATED_ITEMS:
        ext_id = spec["external_id"]
        src_path: Path = spec["src_path"]
        if not src_path.exists():
            raise FileNotFoundError(f"Missing verified source image: {src_path}")

        fig_id = _det_uuid(f"fig:{ext_id}")
        paper_id = _det_uuid(f"paper:{ext_id.split(':')[0]}:{ext_id.split(':')[1]}")
        stem = f"mg_{fig_id[:10]}"

        swatches, color_family = extract_palette_and_family(src_path, top_k=5)
        thumb_path, hd_path, orig_w, orig_h = create_tiered_derivatives(
            src_image=src_path,
            out_dir=IMAGES_DIR,
            file_stem=stem,
            access_tier=spec["access_tier"],
        )

        record = {
            "id": fig_id,
            "paper_id": paper_id,
            "figure_label": spec["figure_label"],
            "figure_type": spec["figure_type"],
            "layout_topology": spec["layout_topology"],
            "visual_styles": spec["visual_styles"],
            "color_palette": [
                {"hex": s.hex, "rgb": s.rgb, "ratio": round(s.ratio, 4)}
                for s in swatches
            ],
            "color_family": color_family,
            "thumb_url": f"/seed/images/{thumb_path.name}",
            "hd_url": f"/seed/images/{hd_path.name}" if hd_path else None,
            "width": orig_w,
            "height": orig_h,
            "caption": spec["caption"],
            "summary_zh": spec["summary_zh"],
            "summary_en": spec["summary_en"],
            "design_takeaways": spec["design_takeaways"],
            "quality_score": spec["quality_score"],
            "source_category": spec["source_category"],
            "venue": spec["venue"],
            "venue_year": spec["venue_year"],
            "award_or_track": spec["award_or_track"],
            "paper_title": spec["paper_title"],
            "paper_authors": spec["paper_authors"],
            "external_id": ext_id,
            "paper_url": spec["paper_url"],
            "github_url": spec["github_url"],
            "license_code": spec["license_code"],
            "access_tier": spec["access_tier"],
            "domains": spec["domains"],
            "created_at": spec["created_at"],
        }
        existing_by_ext[ext_id] = record
        added += 1

    # Put newest / highest-aesthetic curated entries first while keeping balanced order
    final_catalog = list(existing_by_ext.values())
    final_catalog.sort(key=lambda x: (x.get("created_at", ""), x.get("quality_score", 0)), reverse=True)

    # Verify every asset exists on disk
    for item in final_catalog:
        t_file = ROOT_DIR / "web" / "public" / item["thumb_url"].lstrip("/")
        if not t_file.exists():
            raise FileNotFoundError(f"Missing thumb asset: {t_file}")
        if item.get("hd_url"):
            h_file = ROOT_DIR / "web" / "public" / item["hd_url"].lstrip("/")
            if not h_file.exists():
                raise FileNotFoundError(f"Missing hd asset: {h_file}")

    CATALOG_PATH.write_text(json.dumps(final_catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Summary stats
    by_cat: dict[str, int] = {}
    by_venue: dict[str, int] = {}
    mcm_list = []
    for x in final_catalog:
        by_cat[x["source_category"]] = by_cat.get(x["source_category"], 0) + 1
        k = f"{x['source_category']}:{x['venue']}"
        by_venue[k] = by_venue.get(k, 0) + 1
        if x["venue"] == "MCM/ICM (美赛)":
            mcm_list.append(f"{x['venue_year']} | {x['award_or_track']} | {x['figure_type']} | {x['external_id']} | {x['paper_title']}")

    print(f"Removed {removed_count} outdated/watermarked/synthetic entries; added/updated {added} curated entries.")
    print(f"Final catalog total: {len(final_catalog)}")
    print("By category:", by_cat)
    for k, v in sorted(by_venue.items()):
        print(f"  {k:42s}: {v}")
    print("MCM/ICM entries:")
    for m in mcm_list:
        print(" ", m)


if __name__ == "__main__":
    main()
