from __future__ import annotations

import json
import shutil
import sys
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # type: ignore[no-redef]

from figpipe.processors.image_resizer import create_tiered_derivatives  # noqa: E402
from figpipe.processors.palette import extract_palette_and_family  # noqa: E402

CATALOG_PATH = ROOT_DIR / "web" / "public" / "seed" / "catalog.json"
IMAGES_DIR = ROOT_DIR / "web" / "public" / "seed" / "images"
WORK_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_oprize_22_26"
STAGE_DIR = WORK_DIR / "verified_ready"


def _det_uuid(namespace_key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"scifig-gallery:{namespace_key}"))


def prepare_polished_sources() -> dict[str, Path]:
    STAGE_DIR.mkdir(parents=True, exist_ok=True)
    srcs: dict[str, Path] = {}

    # 1. 2024-C #2401298 with generous bottom padding so caption labels inside quadrants stay intact
    with Image.open(WORK_DIR / "wm_test" / "dewm_2401298.png") as im:
        W, H = im.size
        c = im.crop((int(W * 0.072), int(H * 0.080), int(W * 0.928), int(H * 0.483))).convert("RGB")
        p = STAGE_DIR / "mcm_2024_2401298.png"
        c.save(p)
        srcs["mcm:2024:2401298"] = p

    # 2. 2025-E #2515136 with pure white cleanup on empty bottom-center margin
    with Image.open(WORK_DIR / "final_pool" / "2025_E_2515136.png") as im:
        arr = np.array(im.convert("RGB"))
        h, w, _ = arr.shape
        # Clear tiny faint margin area below bottom pink box
        arr[int(h * 0.955) :, :] = 255
        p = STAGE_DIR / "mcm_2025_2515136.png"
        Image.fromarray(arr).save(p)
        srcs["mcm:2025:2515136"] = p

    # 3. 2025-F #2513705 native vector render with full un-clipped bottom margin
    pdf_2513705 = WORK_DIR / "pdfs" / "mcm_2025_F_2513705.pdf"
    if pdf_2513705.is_file():
        doc = fitz.open(str(pdf_2513705))
        pg = doc[3]  # Page 4
        r = pg.rect
        clip = fitz.Rect(r.width * 0.06, r.height * 0.075, r.width * 0.94, r.height * 0.385)
        pix = pg.get_pixmap(clip=clip, dpi=260, alpha=False)
        p = STAGE_DIR / "mcm_2025_2513705.png"
        pix.save(str(p))
        doc.close()
        srcs["mcm:2025:2513705"] = p

    # 4. Also refresh existing 2025-E #2508861 so Scenario 3 at bottom-left has full un-clipped border
    pdf_2508861 = ROOT_DIR / "pipeline" / ".cache" / "mcm_raw_downloads" / "mcm_2025_E_2508861.pdf"
    if pdf_2508861.is_file():
        doc = fitz.open(str(pdf_2508861))
        # Delete repeating header/logo xrefs if any
        pg = doc[1]  # Page 2 holds Figure 1
        r = pg.rect
        # Find exact caption "Figure 1:" y0 on Page 2
        cap_y = r.height * 0.88
        for blk in pg.get_text("blocks"):
            txt = " ".join(str(blk[4]).split())
            if txt.lower().startswith("figure 1"):
                cap_y = blk[1] - 3
                break
        clip = fitz.Rect(r.width * 0.055, r.height * 0.08, r.width * 0.945, cap_y)
        pix = pg.get_pixmap(clip=clip, dpi=260, alpha=False)
        p = STAGE_DIR / "mcm_2025_2508861.png"
        pix.save(str(p))
        doc.close()
        srcs["mcm:2025:2508861"] = p

    # 5. Direct verified clean candidates
    direct_map = {
        "mcm:2025:2521556": WORK_DIR / "clean_candidates" / "2025_C_2521556" / "p4_b1.png",
        "mcm:2025:2521039": WORK_DIR / "clean_candidates" / "2025_F_2521039" / "p4_b1.png",
        "mcm:2024:2419588": WORK_DIR / "clean_candidates" / "2024_D_2419588" / "p4_b1.png",
        "mcm:2024:2410578": WORK_DIR / "clean_candidates" / "2024_E_2410578" / "p4_b1.png",
        "mcm:2024:2401102": WORK_DIR / "clean_candidates" / "2024_E_2401102" / "p4_b1.png",
        "mcm:2024:2400860": WORK_DIR / "clean_candidates" / "2024_E_2400860" / "p5_b1.png",
        "mcm:2024:2425792": WORK_DIR / "clean_candidates" / "2024_B_2425792" / "p5_b1.png",
        "mcm:2024:2400996": WORK_DIR / "clean_candidates" / "2024_A_2400996" / "p5_b1.png",
        "mcm:2023:2311035": WORK_DIR / "clean_candidates" / "2023_C_2311035" / "p6_b1.png",
        "mcm:2023:2307336": WORK_DIR / "clean_candidates" / "2307336_missing",
        "mcm:2022:2213970": WORK_DIR / "clean_candidates" / "2022_B_2213970" / "p6_b1.png",
        "mcm:2022:2204883": WORK_DIR / "clean_candidates" / "2022_C_2204883" / "p3_b1.png",
        "mcm:2022:2208928": WORK_DIR / "clean_candidates" / "2022_D_2208928" / "p4_b1.png",
        "mcm:2022:2202666": WORK_DIR / "clean_candidates" / "2022_E_2202666" / "p6_b1.png",
        "mcm:2022:2208238": WORK_DIR / "clean_candidates" / "2022_F_2208238" / "p3_b1.png",
    }
    direct_map["mcm:2023:2307336"] = WORK_DIR / "clean_candidates" / "2023_E_2307336" / "p6_b1.png"

    for k, sp in direct_map.items():
        if sp.is_file():
            srcs[k] = sp
        else:
            raise FileNotFoundError(f"Expected verified image missing: {sp}")

    return srcs


NEW_OPRIZE_ITEMS: list[dict] = [
    # ==================== 2025 MCM/ICM O-Prize ====================
    {
        "external_id": "mcm:2025:2515136",
        "figure_label": "Figure 1 (Overview of Our Work)",
        "figure_type": "flowchart",
        "layout_topology": "multi_panel_grid",
        "visual_styles": ["flat_card", "icon_rich", "minimal_line"],
        "venue_year": 2025,
        "paper_title": "Agro-Ecosystem Transition: Petri-Food Web, Herbicide-Removal & OAIE Models (2025 ICM Problem E Outstanding Winner #2515136)",
        "paper_authors": ["Team #2515136"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2025/E/2515136.pdf",
        "quality_score": 10,
        "domains": ["Ecological Modeling", "Petri Net & Lotka-Volterra", "EWM Fuzzy Evaluation"],
        "caption": "Figure 1: Overview of Our Work integrating the Petri-Food Web (PFW) Model (top-left amber), Herbicide-Removal Prediction (HRP) Model (top-right periwinkle), and Organic Agriculture Impacts Evaluation (OAIE) Model (bottom rose).",
        "summary_zh": "2025 美赛 E 题 O 奖（#2515136）品字形三色总览图：上方左右并列暖杏黄『Petri 网-食物网动力学扩展』与雾霾蓝『除草剂移除与蝙蝠/啄木鸟生物防治模型』，底部樱花粉通栏承接 EWM 多级模糊综合评价与致农民信。",
        "summary_en": "2025 ICM Problem E O-Prize T-shaped three-module flowchart coupling Petri-Food Web dynamics, Herbicide-Removal species competition, and EWM fuzzy evaluation.",
        "design_takeaways": [
            "三模型论文的黄金『上二下一品字形』构图：上方两个机理仿真模型并驾齐驱，底部一个横向宽幅决策评价模型汇总输出最终一页信（One-page Letter），版面重心稳健。",
            "每个模块角部点缀极简单色生态线描剪影（飞鸟、麦穗、花卉），瞬间提升交叉学科（E 题）的期刊级精致感。",
        ],
        "created_at": "2026-11-29T12:17:50Z",
    },
    {
        "external_id": "mcm:2025:2521039",
        "figure_label": "Figure 1 (Cybersecurity Chessboard Workflow)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "icon_rich", "minimal_line"],
        "venue_year": 2025,
        "paper_title": "The Global Cybersecurity Chessboard: Decoding Crime Distribution and Policy Effectiveness (2025 ICM Problem F Outstanding Winner #2521039)",
        "paper_authors": ["Team #2521039"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2025/F/2521039.pdf",
        "quality_score": 10,
        "domains": ["Cybersecurity Policy", "HISR & LEQR Models", "Global Cybercrime Index"],
        "caption": "Overview workflow connecting Data Collection & Crime Distribution Patterns (top-left teal), Task 3 National Demographic & LEQR Model (bottom-left coral), and HISR Five-Pillar Policy Effectiveness Pentagon leading to Policy Memo (right royal blue).",
        "summary_zh": "2025 美赛 F 题 O 奖（#2521039）现代扁平 UI 卡片式技术路线图：左侧青绿与珊瑚橙双虚线框完成数据分布识别与人口统计 LEQR 回归，右侧宝蓝中心辐射拓扑围绕五维雷达验证网络安全政策效能并输出政策备忘录。",
        "summary_en": "2025 ICM Problem F O-Prize modern UI-card workflow bridging cybercrime distribution, demographic LEQR modeling, and five-pillar policy effectiveness.",
        "design_takeaways": [
            "现代扁平科技感配色（青绿 `#2CA58D` + 珊瑚红 `#E06D53` + 皇家蓝 `#3B5BDB`）：摒弃传统填色大背景，用纯白底板搭配带色描边虚线框与微图标，视觉极度干净。",
        ],
        "created_at": "2026-11-29T12:17:40Z",
    },
    {
        "external_id": "mcm:2025:2513705",
        "figure_label": "Figure 1 (Concentric Task Wheel)",
        "figure_type": "flowchart",
        "layout_topology": "center_radial",
        "visual_styles": ["minimal_line", "icon_rich", "flat_card"],
        "venue_year": 2025,
        "paper_title": "Global Cybersecurity Policy & LDA-DID-MIC Analytical Framework (2025 ICM Problem F Outstanding Winner #2513705)",
        "paper_authors": ["Team #2513705"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2025/F/2513705.pdf",
        "quality_score": 9,
        "domains": ["Cybersecurity Policy", "LDA Topic Modeling", "DID & MIC Analysis"],
        "caption": "Center-radial workflow placing the three core tasks (Task 1~3 Cybersecurity) in a segmented concentric ring, radiating outward to LDA Topic Analysis, Difference-in-Differences (DID), and MIC Correlation & Factor Analysis.",
        "summary_zh": "2025 美赛 F 题 O 奖（#2513705）同心圆环辐射式流程图：以三等分海军蓝扇形环为核心枢纽，向左右对称展开 LDA 政策主题挖掘、双重差分（DID）因果评估与最大信息系数（MIC）因子分析。",
        "summary_en": "2025 ICM Problem F O-Prize concentric-ring radial diagram linking cybersecurity tasks with LDA topic mining, DID, and MIC factor analysis.",
        "design_takeaways": [
            "政策分析题打破常规方框的『同心圆环（Donut Hub）+ 左右辐射卡片』设计：特别适合三问相互支撑、围绕同一核心议题展开的 ICM D/E/F 题型。",
        ],
        "created_at": "2026-11-29T12:17:30Z",
    },

    # ==================== 2024 MCM/ICM O-Prize ====================
    {
        "external_id": "mcm:2024:2401298",
        "figure_label": "Figure 1 (Framework of Our Work)",
        "figure_type": "flowchart",
        "layout_topology": "multi_panel_grid",
        "visual_styles": ["flat_card", "icon_rich", "minimal_line"],
        "venue_year": 2024,
        "paper_title": "Dual-Temporal Bayesian Network & Momentum Dynamics in Tennis (2024 MCM Problem C Outstanding Winner #2401298)",
        "paper_authors": ["Team #2401298"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2024/C/2401298.pdf",
        "quality_score": 10,
        "domains": ["Sports Analytics", "Bayesian Network", "Ljung-Box & Runs Test"],
        "caption": "Figure 1: Four-quadrant Framework of Our Work covering Problem 1 Probability Difference Evaluation (AUC & Sliding Windows), Problem 2 Momentum Hypothesis Testing (Ljung-Box Q & Runs Test), Problem 3 Residual Momentum Prediction, and Problem 4 Cross-Tournament Generalization.",
        "summary_zh": "2024 美赛 C 题 O 奖（#2401298）马卡龙四象限网球势头分析总框架图：薄荷绿（滑动窗口与 AUC 概率差评估）、暖杏橙（游程检验与 Ljung-Box 势头存在性检验）、柠檬绿（朴素二项残差势头预测）与樱花粉（跨赛事泛化）分区精妙。",
        "summary_en": "2024 MCM Problem C O-Prize four-quadrant pastel workflow spanning sliding-window AUC evaluation, Ljung-Box/Runs hypothesis tests, residual momentum prediction, and generalization.",
        "design_takeaways": [
            "四问递进赛题的四象限标杆构图：左列上下串联『量化指标构建 → 统计假设检验』，右列上下推进『预测建模 → 多场景迁移泛化』，右下角点缀网球手插画恰到好处。",
        ],
        "created_at": "2026-11-29T12:17:20Z",
    },
    {
        "external_id": "mcm:2024:2419588",
        "figure_label": "Figure 1 (Hydrology & MPC Framework)",
        "figure_type": "flowchart",
        "layout_topology": "multi_panel_grid",
        "visual_styles": ["flat_card", "icon_rich", "minimal_line"],
        "venue_year": 2024,
        "paper_title": "Adaptive Hydrological Network Simulation & MPC Dam Control for the Great Lakes (2024 ICM Problem D Outstanding Winner #2419588)",
        "paper_authors": ["Team #2419588"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2024/D/2419588.pdf",
        "quality_score": 10,
        "domains": ["Water Resource Optimization", "Model Predictive Control (MPC)", "Multi-Stakeholder Equilibrium"],
        "caption": "Four-quadrant workflow linking Task 1 Hydrology Network Model (precipitation/evaporation/river flow), Task 2 Equilibrium Stakeholder Satisfaction (ESS) Optimal Water Level, Task 3 MPC Dam Control, and Task 4 Bv7 vs. MPC Sensitivity Analysis.",
        "summary_zh": "2024 美赛 D 题 O 奖（#2419588）五大湖水文网络与模型预测控制（MPC）四象限流程图：雾霾蓝、奶杏黄、薄荷青、丁香紫四块虚线面板搭配扁平图标，完整呈现水文子模型、利益相关者均衡水位与 MPC 控制律修正。",
        "summary_en": "2024 ICM Problem D O-Prize four-quadrant pastel workflow integrating Great Lakes hydrological simulation, stakeholder equilibrium water levels, and MPC dam control.",
        "design_takeaways": [
            "控制与运筹优化类（D 题）极佳配色：低饱和冰蓝、薄荷青、暖米黄与淡紫四色虚线母框完全等宽对齐，每个 Task 主节点采用水滴、天平、机器人、扳手扁平图标形成视觉锚点。",
        ],
        "created_at": "2026-11-29T12:17:10Z",
    },
    {
        "external_id": "mcm:2024:2425792",
        "figure_label": "Figure 1 (Prepare-Locate-Search-Extrapolate)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["real_sample_embedded", "flat_card", "icon_rich"],
        "venue_year": 2024,
        "paper_title": "Kalman-CFD Submersible Localization & Voronoi Cooperative Search (2024 MCM Problem B Outstanding Winner #2425792)",
        "paper_authors": ["Team #2425792"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2024/B/2425792.pdf",
        "quality_score": 10,
        "domains": ["Ocean Physics & CFD", "Kalman Filtering", "Voronoi Multi-Agent Search"],
        "caption": "Four-stage pipeline (Prepare → Locate → Search → Extrapolate) combining Ocean CFD & Kalman Filtering drift prediction, Temporal Possibility Distribution & Isobath Search Strategy, and Voronoi Multi-Submersible Cooperation.",
        "summary_zh": "2024 美赛 B 题 O 奖（#2425792）深海潜水器搜救四阶嵌套实景流程图：以橄榄绿『Prepare』、深海蓝『Locate（CFD + 卡尔曼滤波）』、罗兰紫『Search（等深线概率搜索）』与洋红『Extrapolate（Voronoi 多潜器协同）』层层推进，内嵌三维海底地形与轨迹实拍缩略图。",
        "summary_en": "2024 MCM Problem B O-Prize four-stage visual pipeline uniting CFD-Kalman drift localization, isobath probability search, and Voronoi multi-submersible cooperation.",
        "design_takeaways": [
            "物理仿真题（A/B 题）高阶作图技巧：在流程图关键节点旁直接嵌入论文后文真实算出的 3D 地形热力图、三维螺旋下潜轨迹与 Voronoi 分区缩略图，让审稿人在第 3 页就看到全文硬核成果预告！",
        ],
        "created_at": "2026-11-29T12:17:00Z",
    },
    {
        "external_id": "mcm:2024:2410578",
        "figure_label": "Figure 1 (MDI-MSS-MCB Decision Pipeline)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "minimal_line"],
        "venue_year": 2024,
        "paper_title": "Extreme Weather Insurance Underwriting, Site Selection & Heritage Conservation (2024 ICM Problem E Outstanding Winner #2410578)",
        "paper_authors": ["Team #2410578"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2024/E/2410578.pdf",
        "quality_score": 9,
        "domains": ["Actuarial Risk Modeling", "TOPSIS-AHP Site Selection", "Heritage Conservation"],
        "caption": "Panoramic three-stage decision pipeline connecting Extreme Weather Insurance Underwriting (MDI), Property Developer Site Selection (MSS via TOPSIS-AHP), and Historic Building Conservation Valuation (MCB).",
        "summary_zh": "2024 美赛 E 题 O 奖（#2410578）三段式全景决策流水线：用括号虚线框串联保险精算核保模型（MDI）、地产开发选址模型（MSS）与历史建筑保护评估模型（MCB），青绿配暖金圆形徽章节点醒目利落。",
        "summary_en": "2024 ICM Problem E O-Prize panoramic three-module workflow linking extreme-weather insurance underwriting (MDI), developer site selection (MSS), and heritage conservation (MCB).",
        "design_takeaways": [
            "横向三阶段长流程构图：每个虚线子框右下角统一放置金黄色圆形模型缩写徽章（`MDI` → `MSS` → `MCB`），形成清晰的模型命名记忆点。",
        ],
        "created_at": "2026-11-29T12:16:50Z",
    },
    {
        "external_id": "mcm:2024:2401102",
        "figure_label": "Figure 2 (Preservation & Risk Architecture)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "minimal_line"],
        "venue_year": 2024,
        "paper_title": "Sustainability of Extreme-Weather Property Insurance & Landmark Preservation (2024 ICM Problem E Outstanding Winner #2401102)",
        "paper_authors": ["Team #2401102"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2024/E/2401102.pdf",
        "quality_score": 9,
        "domains": ["Property Insurance", "Risk-Willingness Matrix", "Landmark Valuation"],
        "caption": "Morandi sage-green and warm-ochre workflow linking Risk & Development Willingness Index (Where/Whether to Build) with the Historical Landmark Preservation Model across Economic, Cultural, Historical, and Community values.",
        "summary_zh": "2024 美赛 E 题 O 奖（#2401102）莫兰迪鼠尾草绿与暖赭石配色架构图：左半区决策『是否承保/建设』，右半区通过经济、文化、历史、社区四维指标量化历史地标保护价值（HLV）。",
        "summary_en": "2024 ICM Problem E O-Prize Morandi sage-and-ochre workflow coupling risk-willingness siting decisions with four-dimensional landmark preservation valuation.",
        "design_takeaways": [
            "极具高级感的莫兰迪低饱和双色搭配（鼠尾草灰绿 `#8FA98F` + 暖麦杏黄 `#EED6A1` + 冷暖中性灰），非常适合环境、生态与城市规划类论文。",
        ],
        "created_at": "2026-11-29T12:16:40Z",
    },
    {
        "external_id": "mcm:2024:2400860",
        "figure_label": "Figure 1 (Actuarial EAL-CRF & Building Value)",
        "figure_type": "flowchart",
        "layout_topology": "dual_branch_compare",
        "visual_styles": ["flat_card", "minimal_line"],
        "venue_year": 2024,
        "paper_title": "Expected Annual Loss, Community Risk & AHP-CRITIC Heritage Valuation (2024 ICM Problem E Outstanding Winner #2400860)",
        "paper_authors": ["Team #2400860"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2024/E/2400860.pdf",
        "quality_score": 9,
        "domains": ["Actuarial Pricing", "Expected Annual Loss (EAL)", "AHP-CRITIC Weighting"],
        "caption": "Dual-panel workflow pairing Actuarial Insurance Pricing (EAL + CRF → Pure Premium & Bankruptcy Probability → Company Revenue, left ice-blue) with AHP-CRITIC Building Value Quantification across Cultural, Economic, and Historical dimensions (right sand-gold).",
        "summary_zh": "2024 美赛 E 题 O 奖（#2400860）冷暖双栏对称流程图：左栏雾霾冰蓝圆角框推演精算期望年损失（EAL）与破产概率定价链，右栏暖沙金分层树通过 AHP-CRITIC 组合赋权量化建筑保护价值。",
        "summary_en": "2024 ICM Problem E O-Prize dual-panel workflow pairing ice-blue actuarial EAL/CRF pricing with sand-gold AHP-CRITIC building valuation.",
        "design_takeaways": [
            "双主模型并列结构：用大圆角点线外框左右分装『冷色精算风险流』与『暖色人文价值树』，冷暖平衡、留白充足。",
        ],
        "created_at": "2026-11-29T12:16:30Z",
    },
    {
        "external_id": "mcm:2024:2400996",
        "figure_label": "Figure 1 (Ecosystem Stability Workflow)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "minimal_line"],
        "venue_year": 2024,
        "paper_title": "Adaptive-Sex Lamprey Population Iteration & Ecosystem Stability Assessment (2024 MCM Problem A Outstanding Winner #2400996)",
        "paper_authors": ["Team #2400996"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2024/A/2400996.pdf",
        "quality_score": 9,
        "domains": ["Population Dynamics", "Shannon-Wiener Index", "Ecological Stability"],
        "caption": "Workflow of the Ecosystem Stability Assessment Model combining Shannon-Wiener diversity index and species biomass dynamics to evaluate stability metric S across Task 1 and Task 3 scenarios.",
        "summary_zh": "2024 美赛 A 题 O 奖（#2400996）七鳃鳗性别比例与生态系统稳定性评估流程图：嫩草绿主体模型框向右分叉出珊瑚红 Task 3 与 Task 1 双路验证支线，正交折线干脆利落。",
        "summary_en": "2024 MCM Problem A O-Prize ecological workflow linking Shannon-Wiener diversity and biomass shifts to multi-task stability metrics.",
        "design_takeaways": [
            "双层粗细虚线嵌套框搭配 90° 正交箭头分流，将核心生态指标 `S` 的计算过程与两个子问题应用解耦得清清楚楚。",
        ],
        "created_at": "2026-11-29T12:16:20Z",
    },

    # ==================== 2023 MCM/ICM O-Prize ====================
    {
        "external_id": "mcm:2023:2311035",
        "figure_label": "Figure 1 (Wordle Analytical Roadmap)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "minimal_line"],
        "venue_year": 2023,
        "paper_title": "Decoding Wordle: LSTM-XGBoost Forecasting & SVM Difficulty Classification (2023 MCM Problem C Outstanding Winner #2311035)",
        "paper_authors": ["Team #2311035"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2023/C/2311035.pdf",
        "quality_score": 9,
        "domains": ["Time Series & NLP", "LSTM & XGBoost", "SVM RBF Classification"],
        "caption": "Clean horizontal tree roadmap branching Wordle Data Analysis into Performance Prediction (Feature Engineering + XGBoost), Words Difficulty Classification (SVM with RBF Kernel), and Machine-vs-Human Comparative Insights.",
        "summary_zh": "2023 美赛 C 题 O 奖（#2311035）暖米底板青绿树状路线图：深青绿主节点向右展开杏橙、松石绿、藕荷紫三条编号支脉（XGBoost 预测、SVM 难度分级、人机差异对比），极简清爽。",
        "summary_en": "2023 MCM Problem C O-Prize warm-cream horizontal tree roadmap branching Wordle analytics into XGBoost prediction, SVM difficulty grading, and human-vs-machine insights.",
        "design_takeaways": [
            "暖米色（`#FAF8F0`）微底纹画布搭配深青色主干与三色圆角分支卡，视觉柔和不刺眼，是替代传统白底思维导图的极佳高级版式。",
        ],
        "created_at": "2026-11-29T12:16:10Z",
    },
    {
        "external_id": "mcm:2023:2307336",
        "figure_label": "Figure 1 (Light Pollution Risk Network)",
        "figure_type": "flowchart",
        "layout_topology": "center_radial",
        "visual_styles": ["minimal_line", "flat_card"],
        "venue_year": 2023,
        "paper_title": "Four-Dimensional Light Pollution Risk Assessment & Intervention Strategy (2023 ICM Problem E Outstanding Winner #2307336)",
        "paper_authors": ["Team #2307336"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2023/E/2307336.pdf",
        "quality_score": 9,
        "domains": ["Environmental Assessment", "EWM-TOPSIS", "Multi-Criteria Risk"],
        "caption": "Hierarchical radial indicator network converging nine observable urban/ecological metrics (yellow ellipses) into Vegetation, Energy Consumption, and Human Risk sub-indices (royal blue boxes) and overall Risk Level (crimson circle).",
        "summary_zh": "2023 美赛 E 题 O 奖（#2307336）光污染多维风险评价向心辐射图：外围九个柠檬黄观测指标椭圆汇聚至三个皇家蓝准则层方框，最终向心汇入绯红核心『Risk Level』圆节点。",
        "summary_en": "2023 ICM Problem E O-Prize radial evaluation hierarchy aggregating nine environmental observables into three blue risk dimensions and a central crimson Risk Level hub.",
        "design_takeaways": [
            "综合评价类模型（AHP / EWM-TOPSIS / 模糊评价）打破死板三层横排表格的妙招：用『中心红圆目标层 + 十字蓝框准则层 + 外围黄椭圆指标层』向心拓扑呈现指标体系。",
        ],
        "created_at": "2026-11-29T12:16:00Z",
    },

    # ==================== 2022 MCM/ICM O-Prize ====================
    {
        "external_id": "mcm:2022:2213970",
        "figure_label": "Figure 2 (Hydro-Electric Allocation Framework)",
        "figure_type": "flowchart",
        "layout_topology": "top_to_bottom",
        "visual_styles": ["flat_card", "icon_rich", "minimal_line"],
        "venue_year": 2022,
        "paper_title": "Decision System for Optimizing Water & Hydroelectric Allocation in the Colorado River Basin (2022 MCM Problem B Outstanding Winner #2213970)",
        "paper_authors": ["Team #2213970"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2022/B/2213970.pdf",
        "quality_score": 10,
        "domains": ["Water Resource Engineering", "Nonlinear Programming & SA", "Competitive Game Theory"],
        "caption": "Figure 2: Model Framework flanked by vertical Problem Background and Sensitivity Analysis sidebars, progressing vertically from Basic Hydroelectric Theory through Question 1 Simulated Annealing Allocation, Question 2 Five-State Competitive Game (Newton Iteration), to Question 3 Water Scarcity Priority.",
        "summary_zh": "2022 美赛 B 题 O 奖（#2213970）夹心贯通式总框架图：左右两侧暖杏竖条统领『问题背景/数据』与『灵敏度分析』，中央四层色带（樱花粉基础水电耦合 → 薰衣草紫模拟退火配水 → 湖水蓝五州非合作博弈 → 薄荷绿缺水优先级）层层递进，内嵌大坝剖面微缩示意图。",
        "summary_en": "2022 MCM Problem B O-Prize sandwiched four-tier framework progressing from hydroelectric coupling and simulated annealing allocation to five-state game equilibrium.",
        "design_takeaways": [
            "顶会/美赛超经典的『左右贯穿侧边栏 + 中央分层色带』总架构：把贯穿全文的数据准备与灵敏度检验做成左右竖向通栏，中间四横排逐问展开核心模型，版面极其饱满严谨！",
        ],
        "created_at": "2026-11-29T12:15:50Z",
    },
    {
        "external_id": "mcm:2022:2204883",
        "figure_label": "Figure 1 (Gold & Bitcoin Trading Framework)",
        "figure_type": "flowchart",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "icon_rich", "minimal_line"],
        "venue_year": 2022,
        "paper_title": "Gold Strategy for Gold & Bitcoin Quantitative Traders (2022 MCM Problem C Outstanding Winner #2204883)",
        "paper_authors": ["Team #2204883"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2022/C/2204883.pdf",
        "quality_score": 10,
        "domains": ["Quantitative Finance", "LSTM Price Forecasting", "Multi-Objective Linear Programming"],
        "caption": "End-to-end quantitative trading workflow connecting Gold/Bitcoin raw series preprocessing & LSTM forecasting, 6-case Multi-Objective LP Ideal-Point investment strategy, 10-metric benchmark evaluation, and transaction-cost sensitivity mapped to Tasks 1–3.",
        "summary_zh": "2022 美赛 C 题 O 奖（#2204883）量化交易四列全链路框架图：左起金条/比特币双数据源图标，经暖黄『预处理 + LSTM 预测』、奶橙『六情景多目标线性规划』、天蓝『十指标基准回测』与玫瑰粉『交易成本灵敏度』最终映射至右侧 Task 1~3。",
        "summary_en": "2022 MCM Problem C O-Prize four-column quantitative trading pipeline linking LSTM price prediction, 6-case multi-objective LP, 10-metric benchmarking, and cost sensitivity.",
        "design_takeaways": [
            "量化/数据建模题最清晰的『输入图标 → 预测建模 → 决策规划 → 评估与灵敏度 → 题号映射』五段纵向对齐栅格，最后用红虚线大括号优雅包络全局。",
        ],
        "created_at": "2026-11-29T12:15:40Z",
    },
    {
        "external_id": "mcm:2022:2208928",
        "figure_label": "Figure 1 (Flow Chart of Our Work)",
        "figure_type": "flowchart",
        "layout_topology": "multi_panel_grid",
        "visual_styles": ["flat_card", "minimal_line"],
        "venue_year": 2022,
        "paper_title": "A Maturity Evaluation & 3D Optimization Model of Data & Analytics Systems (2022 ICM Problem D Outstanding Winner #2208928)",
        "paper_authors": ["Team #2208928"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2022/D/2208928.pdf",
        "quality_score": 10,
        "domains": ["Information Systems", "EWM-AHP & FESM", "3D Vector Optimization (VOM)"],
        "caption": "Figure 1: Flow Chart of Our Work organized as a clockwise five-step pastel loop: Step 1 DAS Maturity Assessment (EWM-AHP + FESM), Step 2 3D Vector Optimization Model (People-Tech-Process), Step 3 Operational Protocols, Step 4 Scale-Demand Extension, and Step 5 One-Page Letter.",
        "summary_zh": "2022 美赛 D 题 O 奖（#2208928）顺时针五步闭环流程图：上排从『EWM-AHP 成熟度评估』流向『人-技术-流程三维空间向量优化（内嵌 3D 坐标轴）』，下排逆向回流串联实施规程、多规模推广与一页信。",
        "summary_en": "2022 ICM Problem D O-Prize clockwise five-step pastel workflow linking EWM-AHP maturity evaluation, 3D People-Tech-Process vector optimization, and deployment protocols.",
        "design_takeaways": [
            "五阶段流程不拉长条而排成『上二下三 U 型顺时针回环』：不仅完美契合页面宽高比（约 2.2:1），还在右上角直接嵌入三维正交向量图示直观解释三要素协同优化。",
        ],
        "created_at": "2026-11-29T12:15:30Z",
    },
    {
        "external_id": "mcm:2022:2202666",
        "figure_label": "Figure 3 (Forestry Carbon Sequestration Flow)",
        "figure_type": "flowchart",
        "layout_topology": "cyclic_iterative",
        "visual_styles": ["flat_card", "minimal_line", "tensor_math"],
        "venue_year": 2022,
        "paper_title": "To Cut or Not to Cut: Dynamic Carbon Sequestration & Optimal Forest Management (2022 ICM Problem E Outstanding Winner #2202666)",
        "paper_authors": ["Team #2202666"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2022/E/2202666.pdf",
        "quality_score": 9,
        "domains": ["Forestry Carbon Sink", "Dynamic Lifecycle Accounting", "Ecological Optimization"],
        "caption": "Figure 3: Flowchart of the Forestry Carbon Sequestration Model tracking carbon stock transitions across Young/Mature Forests, Harvested Wood Products, Half-life In-Use pools, and Long-term Landfill preservation from Year i to Year i' > i.",
        "summary_zh": "2022 美赛 E 题 O 奖（#2202666）森林碳汇全生命周期流转图：以冰蓝、嫩绿、浅灰紫柔和色块配合宽窄分流箭头与数学状态变量 $C_t(i), C_p(i), C_{use}(i)$，清晰刻画活立木、采伐木制品与填埋碳库的跨期累积回环。",
        "summary_en": "2022 ICM Problem E O-Prize lifecycle carbon-stock flow diagram tracking transitions across young/mature forests, harvested wood products, half-life usage, and landfill pools.",
        "design_takeaways": [
            "机理与物质能量流模型（碳循环、传染病仓室、供应链库存）示范画法：在每个圆角状态块里直接写明对应数学符号（如 $C_t(i)$），让文字框图与正文微分/差分方程实现 1:1 变量对齐！",
        ],
        "created_at": "2026-11-29T12:15:20Z",
    },
    {
        "external_id": "mcm:2022:2208238",
        "figure_label": "Figure 1 (Asteroid Mining Mission Architecture)",
        "figure_type": "flowchart",
        "layout_topology": "cyclic_iterative",
        "visual_styles": ["icon_rich", "flat_card", "minimal_line"],
        "venue_year": 2022,
        "paper_title": "One Space for All, All for an Equitable World: Asteroid Mining Equity & Orbital Architecture (2022 ICM Problem F Outstanding Winner #2208238)",
        "paper_authors": ["Team #2208238"],
        "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2022/F/2208238.pdf",
        "quality_score": 9,
        "domains": ["Space Policy & Economics", "Orbital Mission Planning", "Theil Equity Index"],
        "caption": "Figure 1: General six-stage orbital mission architecture for asteroid mining progressing from 400km EPO Earth departure (Stage 1–2), asteroid rendezvous & long-term mining (Stage 3–4), to return trajectory & high-elliptical aerobraking (Stage 5–6).",
        "summary_zh": "2022 美赛 F 题 O 奖（#2208238）小行星采矿六阶段轨道任务流程图：用红蓝双色椭圆轨道虚线串联起近地出发、转移交会、驻留采矿与气动减速返回六个阶段标注卡，兼具工程直观性与视觉张力。",
        "summary_en": "2022 ICM Problem F O-Prize six-stage orbital mission flowchart tracing Earth departure, asteroid rendezvous, mining operations, and aerobraking return trajectories.",
        "design_takeaways": [
            "航空航天/交通路径类赛题的『物理轨迹底图 + 阶段气泡卡片标注』结合法：用真实椭圆转移轨道代替死板矩形连线，一眼看懂全周期任务阶段。",
        ],
        "created_at": "2026-11-29T12:15:10Z",
    },
]


def main() -> None:
    srcs = prepare_polished_sources()

    catalog: list[dict] = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    by_ext: dict[str, dict] = {item["external_id"]: item for item in catalog}

    # Update existing 2508861 image with un-clipped bottom border if present
    if "mcm:2025:2508861" in srcs and "mcm:2025:2508861" in by_ext:
        rec_861 = by_ext["mcm:2025:2508861"]
        fig_id = rec_861["id"]
        stem = f"mg_{fig_id[:10]}"
        swatches, color_family = extract_palette_and_family(srcs["mcm:2025:2508861"], top_k=5)
        thumb_path, hd_path, orig_w, orig_h = create_tiered_derivatives(
            src_image=srcs["mcm:2025:2508861"],
            out_dir=IMAGES_DIR,
            file_stem=stem,
            access_tier=rec_861["access_tier"],
        )
        rec_861["thumb_url"] = f"/seed/images/{thumb_path.name}"
        rec_861["hd_url"] = f"/seed/images/{hd_path.name}" if hd_path else None
        rec_861["width"] = orig_w
        rec_861["height"] = orig_h
        rec_861["color_palette"] = [
            {"hex": s.hex, "rgb": s.rgb, "ratio": round(s.ratio, 4)} for s in swatches
        ]
        rec_861["color_family"] = color_family
        print("Refreshed mcm:2025:2508861 un-clipped derivatives.")

    added = 0
    for spec in NEW_OPRIZE_ITEMS:
        ext_id = spec["external_id"]
        src_path = srcs[ext_id]

        fig_id = _det_uuid(f"fig:{ext_id}")
        paper_id = _det_uuid(f"paper:{ext_id}")
        stem = f"mcm_{spec['venue_year']}_{ext_id.split(':')[-1]}"

        swatches, color_family = extract_palette_and_family(src_path, top_k=5)
        thumb_path, hd_path, orig_w, orig_h = create_tiered_derivatives(
            src_image=src_path,
            out_dir=IMAGES_DIR,
            file_stem=stem,
            access_tier="restricted_preview",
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
            "source_category": "math_modeling",
            "venue": "MCM/ICM (美赛)",
            "venue_year": spec["venue_year"],
            "award_or_track": "O-Prize",
            "paper_title": spec["paper_title"],
            "paper_authors": spec["paper_authors"],
            "external_id": ext_id,
            "paper_url": spec["paper_url"],
            "github_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers",
            "license_code": "COMAP-Archive",
            "access_tier": "restricted_preview",
            "domains": spec["domains"],
            "created_at": spec["created_at"],
        }
        by_ext[ext_id] = record
        added += 1

    final_catalog = list(by_ext.values())
    final_catalog.sort(
        key=lambda x: (x.get("created_at", ""), x.get("quality_score", 0)),
        reverse=True,
    )

    # Verify every asset exists on disk
    for item in final_catalog:
        t_file = ROOT_DIR / "web" / "public" / item["thumb_url"].lstrip("/")
        if not t_file.exists():
            raise FileNotFoundError(f"Missing thumb asset: {t_file}")

    CATALOG_PATH.write_text(
        json.dumps(final_catalog, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # Clean up temporary bulk downloaded PDFs (~1.2 GB) now that clean derivatives are generated
    pdfs_tmp = WORK_DIR / "pdfs"
    if pdfs_tmp.is_dir():
        shutil.rmtree(pdfs_tmp, ignore_errors=True)

    mcm_items = [x for x in final_catalog if x["venue"] == "MCM/ICM (美赛)"]
    by_yr: dict[int, int] = {}
    for x in mcm_items:
        by_yr[x["venue_year"]] = by_yr.get(x["venue_year"], 0) + 1

    print(f"Successfully imported {added} new verified O-Prize flowcharts!")
    print(f"Total MCM/ICM O-Prize flowcharts in catalog: {len(mcm_items)} -> by year: {dict(sorted(by_yr.items()))}")
    print(f"Total gallery figures: {len(final_catalog)}")


if __name__ == "__main__":
    main()
