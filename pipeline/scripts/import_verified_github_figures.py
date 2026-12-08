from __future__ import annotations

import hashlib
import json
import shutil
import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

from figpipe.processors.image_resizer import create_tiered_derivatives
from figpipe.processors.palette import extract_palette_and_family

CACHE_P1 = ROOT_DIR / "pipeline" / ".cache" / "gh_curated"
CACHE_P2 = ROOT_DIR / "pipeline" / ".cache" / "gh_curated_part2"
DERIV_DIR = ROOT_DIR / "pipeline" / ".cache" / "gh_derivatives"
SEED_DIR = ROOT_DIR / "web" / "public" / "seed"
SEED_IMG_DIR = SEED_DIR / "images"


def _stable_uuid(seed: str) -> str:
    return str(uuid.UUID(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]))


CURATED_GITHUB_ITEMS = [
    {
        "src": CACHE_P2 / "gh_THPCILab_DAT_MPNN" / "fig_1.png",
        "source_category": "journal",
        "venue": "Nature Machine Intelligence",
        "venue_year": 2024,
        "award_or_track": "Featured",
        "paper_title": "Dual adaptive training of photonic neural networks",
        "paper_authors": ["THPCILab (Tsinghua University)"],
        "external_id": "doi:10.1038/s42256-023-00723-4",
        "paper_url": "https://doi.org/10.1038/s42256-023-00723-4",
        "github_url": "https://github.com/THPCILab/DAT_MPNN",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "figure_label": "Fig. 1 (Framework)",
        "figure_type": "flowchart",
        "layout_topology": "cyclic_iterative",
        "visual_styles": ["flat_card", "real_sample_embedded", "isometric_3d"],
        "caption": "Dual adaptive training framework coupling the physical photonic neural network (PNN) system with systematic error prediction networks (SEPN) via a 4-step measurement, extraction, and optimization loop.",
        "summary_zh": "Nature Machine Intelligence 物理-数字双系统闭环训练流程图：上下对称排布光学物理系统与数字误差预测网络，中央用 ①~④ 四色带编号箭头串起双向自适应优化闭环。",
        "summary_en": "Nature Machine Intelligence physical-digital twin cyclic training workflow with numbered 4-stage feedback arrows.",
        "design_takeaways": [
            "涉及『物理实验硬件 ⇄ 数值代理模型（Digital Twin）』的交叉学科顶刊或数模物理题，采用上下对称大框 + 中央四色闭环控制器是最清晰的叙事结构。",
            "在复杂闭环流中使用带圆圈序号（① Measurement → ② Extraction → ③/④ Optimization）明确阅读起点与先后时序，避免读者在环路中迷失。",
            "左右两侧对称放置输入多模态信号与输出下游任务实例，形成『输入 → 双闭环核心 → 应用输出』的三段式黄金动线。",
        ],
        "quality_score": 10,
        "domains": ["Photonic AI", "Physical Modeling", "Optimization"],
        "created_at": "2026-11-25T09:30:00Z",
    },
    {
        "src": CACHE_P1 / "gh_thuml_iTransformer" / "fig_1.png",
        "source_category": "conference",
        "venue": "ICLR",
        "venue_year": 2024,
        "award_or_track": "Spotlight",
        "paper_title": "iTransformer: Inverted Transformers Are Effective for Time Series Forecasting",
        "paper_authors": ["Yong Liu", "Tengge Hu", "Haoran Zhang", "Haixu Wu", "Shiyu Wang", "Lintao Ma", "Mingsheng Long"],
        "external_id": "arxiv:2310.06625",
        "paper_url": "https://arxiv.org/abs/2310.06625",
        "github_url": "https://github.com/thuml/iTransformer",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "figure_label": "Figure 1 (Motivation)",
        "figure_type": "motivation",
        "layout_topology": "dual_branch_compare",
        "visual_styles": ["isometric_3d", "minimal_line"],
        "caption": "Comparison between traditional Transformer View (embedding multivariate points of the same timestamp into one temporal token) and our iTransformer View (inverting dimensions to embed each variate's whole series independently).",
        "summary_zh": "ICLR Spotlight 现象级时序动机对比图：上下对比传统按时间步切分 Token（红框混杂多变量）与本文按变量整条序列切分 Token（蓝虚线框）的本质差异。",
        "summary_en": "Iconic top-vs-bottom motivation diagram contrasting temporal tokens vs. inverted variate tokens with 3D tensor blocks.",
        "design_takeaways": [
            "左侧用一个醒目的紫色粗箭头『Invert』连接上下两个视角，仅靠一词一箭头就把整篇论文的核心 Idea 印在审稿人脑海里。",
            "左边画原始时间序列切片方式（竖向红实线 vs 横向蓝虚线框），右边紧跟对应的 3D 立方体张量形状变化，把抽象的矩阵转置维度直观可视化。",
            "三条时间序列曲线固定采用青蓝、墨绿、暖黄三色，并在右侧立方体中严格保持同色映射，跨子图视觉追踪零负担。",
        ],
        "quality_score": 10,
        "domains": ["Time-Series", "Transformer"],
        "created_at": "2026-11-25T09:29:00Z",
    },
    {
        "src": CACHE_P1 / "gh_princeton-nlp_tree-of-thought-llm" / "fig_1.png",
        "source_category": "conference",
        "venue": "NeurIPS",
        "venue_year": 2023,
        "award_or_track": "Oral",
        "paper_title": "Tree of Thoughts: Deliberate Problem Solving with Large Language Models",
        "paper_authors": ["Shunyu Yao", "Dian Yu", "Jeffrey Zhao", "Izhak Shafran", "Thomas L. Griffiths", "Yuan Cao", "Karthik Narasimhan"],
        "external_id": "arxiv:2305.10601",
        "paper_url": "https://arxiv.org/abs/2305.10601",
        "github_url": "https://github.com/princeton-nlp/tree-of-thought-llm",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "figure_label": "Figure 1 (Teaser)",
        "figure_type": "motivation",
        "layout_topology": "left_to_right",
        "visual_styles": ["minimal_line", "flat_card"],
        "caption": "Schematic illustrating various approaches to problem solving with LLMs: (a) Input-Output Prompting, (b) Chain-of-Thought, (c) Self-Consistency with CoT, and (d) Tree of Thoughts (ToT).",
        "summary_zh": "NeurIPS Oral 推理范式演进动机图：从左至右并列展示单步 IO → 线性链 CoT → 多链投票 CoT-SC → 树搜索剪枝 ToT 的拓扑升维过程。",
        "summary_en": "Evolutionary 4-column motivation diagram from IO and CoT to Tree-of-Thoughts search and pruning.",
        "design_takeaways": [
            "当你提出的新方法是对前人 2~3 代经典范式的结构泛化时，采用『(a) → (b) → (c) ┆ (d) Ours』四列递进对比是最具说服力的开篇构图。",
            "在前三列克制地使用低饱和浅灰表示历史基线，仅在竖虚线右侧的本文方法（ToT）中启用高对比森林绿（保留路径）与浅珊瑚粉（剪枝分支）。",
            "极度克制的文字量（全图几乎只有 Input / Output / thought 图例），靠纯粹的图论拓扑形状传递核心思想。",
        ],
        "quality_score": 10,
        "domains": ["NLP", "Reasoning", "LLM"],
        "created_at": "2026-11-25T09:28:00Z",
    },
    {
        "src": CACHE_P1 / "gh_Sense-X_UniFormer" / "fig_1.png",
        "source_category": "journal",
        "venue": "IEEE TPAMI",
        "venue_year": 2023,
        "award_or_track": None,
        "paper_title": "UniFormer: Unifying Convolution and Self-Attention for Visual Recognition",
        "paper_authors": ["Kunchang Li", "Yali Wang", "Junhao Zhang", "Peng Gao", "Guanglu Song", "Yu Liu", "Hongsheng Li", "Yu Qiao"],
        "external_id": "arxiv:2201.09450",
        "paper_url": "https://arxiv.org/abs/2201.09450",
        "github_url": "https://github.com/Sense-X/UniFormer",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "figure_label": "Fig. 2 (Overall Architecture)",
        "figure_type": "architecture",
        "layout_topology": "top_to_bottom",
        "visual_styles": ["isometric_3d", "flat_card", "tensor_math"],
        "caption": "Overall framework of UniFormer consisting of four hierarchical stages, with bottom zoom-in detailing Dynamic Position Embedding (DPE), Multi-Head Relation Aggregator (MHRA), and FFN.",
        "summary_zh": "IEEE TPAMI 视觉骨干网标准『宏观金字塔 + 微观算子放大』双层架构图：上层用立体块直观体现特征图尺寸递减，下层虚线展开单块内部计算图。",
        "summary_en": "Two-tier hierarchical backbone architecture combining top 3D stage cuboids with bottom zoomed-in block internals.",
        "design_takeaways": [
            "视觉/时空骨干网络最经典的上下双层构图：上半部展示宏观 Stage 1~4 通道翻倍与空间下采样（用红色高亮标注关键步长变化 T/2），下半部用虚线梯形引出单个 Stage_i 的内部细节。",
            "珊瑚粉底框内用三种柔和暖冷色块（淡蓝 DPE、暖黄叠卡 MHRA、浅绿 FFN）区分三大功能子单元，叠放虚线框巧妙表示多头并行（Multi-Head）。",
        ],
        "quality_score": 10,
        "domains": ["CV", "Backbone", "Video Understanding"],
        "created_at": "2026-11-25T09:27:00Z",
    },
    {
        "src": CACHE_P1 / "gh_KimMeen_Time-LLM" / "fig_1.png",
        "source_category": "conference",
        "venue": "ICLR",
        "venue_year": 2024,
        "award_or_track": None,
        "paper_title": "Time-LLM: Time Series Forecasting by Reprogramming Large Language Models",
        "paper_authors": ["Ming Jin", "Shiyu Wang", "Lintao Ma", "Zhixuan Chu", "James Y. Zhang", "Xiaoming Shi", "Pin-Yu Chen", "Yuxuan Liang", "Yuan-Fang Li", "Shirui Pan", "Qingsong Wen"],
        "external_id": "arxiv:2310.01728",
        "paper_url": "https://arxiv.org/abs/2310.01728",
        "github_url": "https://github.com/KimMeen/Time-LLM",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "figure_label": "Figure 2 (Model Framework)",
        "figure_type": "architecture",
        "layout_topology": "center_radial",
        "visual_styles": ["flat_card", "icon_rich"],
        "caption": "The model framework of Time-LLM, illustrating input patching, Prompt-as-Prefix, Patch Reprogramming with text prototypes, frozen LLM backbone, and output linear projection.",
        "summary_zh": "ICLR 大模型重编程整体框架图：中央自下而上串联主干数据流，左右四角用虚线框对称展开子模块，底部配齐『❄️冻结 / 🔥训练 / 正反向梯度』标准图例。",
        "summary_en": "Central vertical LLM reprogramming pipeline flanked by four zoomed-in sub-module boxes and clear freeze/train legends.",
        "design_takeaways": [
            "做 Foundation Model 微调/Adapter 类论文必学的图例设计：用雪花❄️与火焰🔥图标标记每个模块是否更新权重，并用黑/红双色并排小箭头标明反向传播梯度截止位置！",
            "使用带红圈数字 ①~⑤ 引导审稿人按数据流顺序阅读，即便四角有四个展开子框也完全不会看乱。",
        ],
        "quality_score": 10,
        "domains": ["Time-Series", "LLM", "Multimodal"],
        "created_at": "2026-11-25T09:26:00Z",
    },
    {
        "src": CACHE_P1 / "gh_lllyasviel_ControlNet" / "fig_2.png",
        "source_category": "conference",
        "venue": "ICCV",
        "venue_year": 2023,
        "award_or_track": "Marr Prize (Best Paper)",
        "paper_title": "Adding Conditional Control to Text-to-Image Diffusion Models",
        "paper_authors": ["Lvmin Zhang", "Anyi Rao", "Maneesh Agrawala"],
        "external_id": "arxiv:2302.05543:arch",
        "paper_url": "https://arxiv.org/abs/2302.05543",
        "github_url": "https://github.com/lllyasviel/ControlNet",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "figure_label": "Figure 3 (Architecture)",
        "figure_type": "architecture",
        "layout_topology": "dual_branch_compare",
        "visual_styles": ["minimal_line", "flat_card", "tensor_math"],
        "caption": "Stable Diffusion's U-Net architecture connected with a ControlNet on the encoder blocks and middle block via zero-convolution residual links.",
        "summary_zh": "ICCV 马尔奖（最佳论文）ControlNet 全网架构图：左灰（冻结主干 U-Net 沙漏阶梯）右蓝（可训练副本 + 零卷积跳连），极简克制却把每一层分辨率对齐交代得清清楚楚。",
        "summary_en": "ICCV Best Paper parallel U-Net architecture pairing gray locked Stable Diffusion blocks with cyan trainable ControlNet copies.",
        "design_takeaways": [
            "插件式（Plug-and-Play）改进模型绘图的教科书：原模型全部画成浅灰+小锁头图标，自己新增的分支全部画成清透青蓝色并用浅蓝虚线框整体包裹，一眼分清『哪些是前人的、哪些是我的』。",
            "通过圆角矩形宽度的对称阶梯收窄与放宽（64×64 → 32×32 → 16×16 → 8×8），无需画立体块就能自然呈现 U-Net 编码-解码空间尺度。",
        ],
        "quality_score": 10,
        "domains": ["CV", "Diffusion", "Image Generation"],
        "created_at": "2026-11-25T09:25:00Z",
    },
    {
        "src": CACHE_P1 / "gh_lllyasviel_ControlNet" / "fig_1.png",
        "source_category": "conference",
        "venue": "ICCV",
        "venue_year": 2023,
        "award_or_track": "Marr Prize (Best Paper)",
        "paper_title": "Adding Conditional Control to Text-to-Image Diffusion Models",
        "paper_authors": ["Lvmin Zhang", "Anyi Rao", "Maneesh Agrawala"],
        "external_id": "arxiv:2302.05543:module",
        "paper_url": "https://arxiv.org/abs/2302.05543",
        "github_url": "https://github.com/lllyasviel/ControlNet",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "figure_label": "Figure 2 (ControlNet Block)",
        "figure_type": "module",
        "layout_topology": "dual_branch_compare",
        "visual_styles": ["minimal_line", "flat_card"],
        "caption": "A neural network block (a) before and (b) after attaching a ControlNet trainable copy bridged by two zero-convolution layers.",
        "summary_zh": "ICCV 最佳论文核心算子模块图：极简『(a) Before ∣ (b) After』单栏小图，仅用 5 个圆角框就讲透零卷积旁路注入原理。",
        "summary_en": "Minimalist Before-vs-After neural block diagram illustrating locked weights and zero-convolution side connections.",
        "design_takeaways": [
            "在展示复杂全网大图之前，先放一张高度抽象的『单模块 (a) Before vs (b) After』原理图，先降维讲懂最小单元，再升维铺开完整网络。",
            "辅助控制信号 c 统一采用青色线条，主干信号 x→y 保持中性灰线条，在 ⊕ 节点处汇合，信息流向极度干净。",
        ],
        "quality_score": 9,
        "domains": ["CV", "Diffusion"],
        "created_at": "2026-11-25T09:24:00Z",
    },
    {
        "src": CACHE_P1 / "gh_stanford-oval_storm" / "fig_2.jpg",
        "source_category": "conference",
        "venue": "NAACL",
        "venue_year": 2024,
        "award_or_track": None,
        "paper_title": "Assisting in Writing Wikipedia-like Articles From Scratch with Large Language Models (STORM / Co-STORM)",
        "paper_authors": ["Yijia Shao", "Yucheng Jiang", "Theodore A. Kanell", "Peter Xu", "Omar Khattab", "Monica S. Lam"],
        "external_id": "arxiv:2402.14207:workflow",
        "paper_url": "https://arxiv.org/abs/2402.14207",
        "github_url": "https://github.com/stanford-oval/storm",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "figure_label": "Figure 2 (Workflow)",
        "figure_type": "flowchart",
        "layout_topology": "top_to_bottom",
        "visual_styles": ["flat_card", "icon_rich"],
        "caption": "Overview of the Co-STORM collaborative discourse and multi-agent pipeline integrating Perspective-Guided Expert Pipeline and Moderator Pipeline.",
        "summary_zh": "斯坦福 STORM 多智能体协作完整工作流程图：上层展示动态思维导图与多角色对话实例，下层用浅蓝/浅粉双泳道拆解专家检索流与主持人调度流。",
        "summary_en": "Stanford Co-STORM workflow pairing concrete upper discourse examples with lower dual-swimlane agent pipelines.",
        "design_takeaways": [
            "Agent / 应用系统论文高分画法：上半部放一个『带真实 Prompt 例子（如 AlphaFold 3）的交互界面抽象图』建立直观体感，下半部紧跟严谨的算法决策流程图。",
            "并行两条后台 Pipeline 采用极浅的淡蓝与淡粉无边框色带做泳道背景（Swimlane），既区分了不同角色的职责域，又不会产生过多嵌套黑框的压迫感。",
        ],
        "quality_score": 9,
        "domains": ["NLP", "Agent", "RAG"],
        "created_at": "2026-11-25T09:23:00Z",
    },
    {
        "src": CACHE_P1 / "gh_thuml_iTransformer" / "fig_2.png",
        "source_category": "conference",
        "venue": "ICLR",
        "venue_year": 2024,
        "award_or_track": "Spotlight",
        "paper_title": "iTransformer: Inverted Transformers Are Effective for Time Series Forecasting",
        "paper_authors": ["Yong Liu", "Tengge Hu", "Haoran Zhang", "Haixu Wu", "Shiyu Wang", "Lintao Ma", "Mingsheng Long"],
        "external_id": "arxiv:2310.06625:arch",
        "paper_url": "https://arxiv.org/abs/2310.06625",
        "github_url": "https://github.com/thuml/iTransformer",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "figure_label": "Figure 2 (Architecture)",
        "figure_type": "architecture",
        "layout_topology": "center_radial",
        "visual_styles": ["isometric_3d", "flat_card", "tensor_math"],
        "caption": "Overall structure of iTransformer composed of (a) series-wise embedding, (b) multivariate self-attention correlation map, (c) shared feed-forward network, and (d) temporal layer normalization.",
        "summary_zh": "ICLR iTransformer 中心主干+四角放射展开框架图：把标准 Transformer 块竖置居中，向左右四角引出 (a)~(d) 四个模块的张量级微观图解。",
        "summary_en": "Center-spine TrmBlock architecture radially expanded into four detailed tensor mechanism panels (a)-(d).",
        "design_takeaways": [
            "当主干架构本身很简洁（如标准 Encoder 堆叠），但每个组件内部操作含义发生变化时，用『居中窄主干 + 四角大详图』布局空间利用率最高。",
            "在 (b) 自注意力子图中嵌入真实的热力相关性矩阵图（Multivariate Correlations Map），让理论解释与可视化证据合二为一。",
        ],
        "quality_score": 9,
        "domains": ["Time-Series", "Transformer"],
        "created_at": "2026-11-25T09:22:00Z",
    },
    {
        "src": CACHE_P2 / "gh_NVlabs_Sana" / "fig_1.png",
        "source_category": "conference",
        "venue": "ICLR",
        "venue_year": 2025,
        "award_or_track": "Oral",
        "paper_title": "Sana: Efficient High-Resolution Image Synthesis with Linear Diffusion Transformer",
        "paper_authors": ["Enze Xie", "Junsong Chen", "Junyu Chen", "Han Cai", "Haotian Tang", "Yujun Lin", "Zhekai Zhang", "Muyang Li", "Ligeng Zhu", "Yao Lu", "Song Han"],
        "external_id": "arxiv:2410.10629",
        "paper_url": "https://arxiv.org/abs/2410.10629",
        "github_url": "https://github.com/NVlabs/Sana",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "figure_label": "Figure 1 (Pipeline Matrix)",
        "figure_type": "flowchart",
        "layout_topology": "multi_panel_grid",
        "visual_styles": ["flat_card", "icon_rich"],
        "caption": "Overview of the SANA model family pipelines spanning Linear DiT 4K synthesis, adversarial distillation sprint, world modeling, streaming video, and RL post-training.",
        "summary_zh": "NVIDIA ICLR Oral 2×4 多子图技术路线矩阵：8 个子方向各自采用独立主题色绘制 4 步极简横排流程图，适合多任务框架总览或数模多问求解汇总图。",
        "summary_en": "2x4 color-coded mini-pipeline grid summarizing eight modular generation, distillation, and RL workflows.",
        "design_takeaways": [
            "当系统包含 4~8 个并列子任务（或数学建模论文有问题一至问题四多个独立子模型）时，采用统一网格卡片 + 『一格一主色』微型流程图极具现代科技感。",
            "每个子流程图严格控制在 3~5 个圆角方框以内，顶部配线性图标与一句话功能副标题，信息密度高而不乱。",
        ],
        "quality_score": 9,
        "domains": ["CV", "Diffusion", "Video Generation"],
        "created_at": "2026-11-25T09:21:00Z",
    },
    {
        "src": CACHE_P2 / "gh_NVlabs_FoundationPose" / "fig_1.jpg",
        "source_category": "conference",
        "venue": "CVPR",
        "venue_year": 2024,
        "award_or_track": "Highlight",
        "paper_title": "FoundationPose: Unified 6D Pose Estimation and Tracking of Novel Objects",
        "paper_authors": ["Bowen Wen", "Wei Yang", "Jan Kautz", "Stan Birchfield"],
        "external_id": "arxiv:2312.08344",
        "paper_url": "https://arxiv.org/abs/2312.08344",
        "github_url": "https://github.com/NVlabs/FoundationPose",
        "license_code": "NVIDIA-Source-License",
        "access_tier": "restricted_preview",
        "figure_label": "Figure 1 (Teaser)",
        "figure_type": "motivation",
        "layout_topology": "left_to_right",
        "visual_styles": ["real_sample_embedded", "minimal_line"],
        "caption": "FoundationPose unified framework supporting both model-based and model-free setups for both 6D object pose estimation and tracking, outperforming specialized methods across all four regimes.",
        "summary_zh": "CVPR Highlight 经典『电路开关 + 雷达图』首页动机图：左侧用双刀开关符号直观体现一套通用模型组合切换 4 类任务设置，右侧雷达图面积全方位包络专用基线。",
        "summary_en": "CVPR Highlight teaser pairing a combinatorial circuit-switch task diagram with a 4-axis capability radar plot.",
        "design_takeaways": [
            "通用/统一模型（Unified Model）开篇立意神器：左边画『多输入开关 × 多输出开关』组合拓扑，右边画多维雷达图（前人方法只是坐标轴上的孤立散点，而 Ours 连成饱满的多边形覆盖全场）！",
        ],
        "quality_score": 9,
        "domains": ["CV", "Robotics", "3D Pose"],
        "created_at": "2026-11-25T09:20:00Z",
    },
    {
        "src": CACHE_P1 / "gh_OpenBMB_ChatDev" / "fig_2.png",
        "source_category": "conference",
        "venue": "NeurIPS",
        "venue_year": 2025,
        "award_or_track": None,
        "paper_title": "Multi-Agent Collaboration via Evolving Orchestration (Puppeteer)",
        "paper_authors": ["Yufan Dang", "Chen Qian", "Xueheng Luo", "Jingru Fan", "Zihao Xie", "Ruijie Shi", "Weize Chen", "Cheng Yang", "Xiaoyin Che", "Ye Tian", "Xuantang Xiong", "Lei Han", "Zhiyuan Liu", "Maosong Sun"],
        "external_id": "arxiv:2505.19591",
        "paper_url": "https://arxiv.org/abs/2505.19591",
        "github_url": "https://github.com/OpenBMB/ChatDev",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "figure_label": "Figure 1 (Concept & Topology)",
        "figure_type": "motivation",
        "layout_topology": "left_to_right",
        "visual_styles": ["icon_rich", "minimal_line"],
        "caption": "Conceptual illustration of Puppeteer-style centralized multi-agent orchestration: mapping the puppeteer-puppet metaphor to dynamic policy-driven agent graph sequencing and pruning.",
        "summary_zh": "清华 OpenBMB『视觉隐喻 + 图拓扑演化』创意动机图：左半部用暖棕色调提线木偶舞台建立直觉，右半部严格映射为强化学习策略动态激活与剪枝智能体节点。",
        "summary_en": "Metaphor-to-formalism motivation diagram mapping a puppeteer stage to dynamic RL multi-agent graph orchestration.",
        "design_takeaways": [
            "顶会高审美叙事技巧『左隐喻、右形式化』：当算法名字带有鲜明现实隐喻（如 Puppeteer 提线木偶）时，右上角一定要放一组符号对照表（十字架=Policy，双线=Orchestrate，圆圈=Agent，剪刀=Environment），实现艺术感与数学严谨性的无缝衔接。",
        ],
        "quality_score": 9,
        "domains": ["Agent", "Multi-Agent RL", "LLM"],
        "created_at": "2026-11-25T09:19:00Z",
    },
    {
        "src": CACHE_P1 / "gh_Sense-X_UniFormer" / "fig_2.png",
        "source_category": "journal",
        "venue": "IEEE TPAMI",
        "venue_year": 2023,
        "award_or_track": None,
        "paper_title": "UniFormer: Unifying Convolution and Self-Attention for Visual Recognition",
        "paper_authors": ["Kunchang Li", "Yali Wang", "Junhao Zhang", "Peng Gao", "Guanglu Song", "Yu Liu", "Hongsheng Li", "Yu Qiao"],
        "external_id": "arxiv:2201.09450:hourglass",
        "paper_url": "https://arxiv.org/abs/2201.09450",
        "github_url": "https://github.com/Sense-X/UniFormer",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "figure_label": "Fig. 4 (Hourglass Module)",
        "figure_type": "module",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "tensor_math"],
        "caption": "Hourglass UniFormer Block illustrating Score Token guidance, token ranking, low-score fusion (Token Shrinking), and Token Recovering.",
        "summary_zh": "IEEE TPAMI Token 剪枝与恢复算子细节图：通过方块阵列的明暗绿渐变直观可视化重要性打分排序、冗余融合压缩与尺寸还原全过程。",
        "summary_en": "Token-pruning module diagram visualizing similarity ranking, token shrinking fusion, and recovery via shaded token grids.",
        "design_takeaways": [
            "画序列压缩 / Token 剪枝 / 特征筛选机制时，用一列带深浅颜色渐变的离散小方格 + 多对一汇聚细箭头（fusion）比单纯写公式直观十倍。",
            "仅在训练阶段启用、推理阶段丢弃的辅助监督分支，用红色斜体字『only for training』配合红色虚线箭头标出，杜绝审稿人误解推理开销。",
        ],
        "quality_score": 9,
        "domains": ["CV", "Efficient AI"],
        "created_at": "2026-11-25T09:18:00Z",
    },
    {
        "src": CACHE_P1 / "gh_KimMeen_Time-LLM" / "fig_2.png",
        "source_category": "conference",
        "venue": "ICLR",
        "venue_year": 2024,
        "award_or_track": None,
        "paper_title": "Time-LLM: Time Series Forecasting by Reprogramming Large Language Models",
        "paper_authors": ["Ming Jin", "Shiyu Wang", "Lintao Ma", "Zhixuan Chu", "Qingsong Wen"],
        "external_id": "arxiv:2310.01728:reprogram",
        "paper_url": "https://arxiv.org/abs/2310.01728",
        "github_url": "https://github.com/KimMeen/Time-LLM",
        "license_code": "Apache-2.0",
        "access_tier": "open_hd",
        "figure_label": "Figure 3 (Patch Reprogramming)",
        "figure_type": "module",
        "layout_topology": "left_to_right",
        "visual_styles": ["flat_card", "minimal_line"],
        "caption": "Detailed illustration of (a) Patch Reprogramming from source text prototypes to target time-series patches and (b) comparison between Patch-as-Prefix and Prompt-as-Prefix.",
        "summary_zh": "ICLR 跨模态对齐与前缀提示范式对比图：左子图用彩色三角原型连接词表与时序切片，右子图并排对比两种输入拼接顺序的优劣。",
        "summary_en": "Detailed mechanism illustration of text-prototype patch reprogramming and Prompt-as-Prefix vs. Patch-as-Prefix.",
        "design_takeaways": [
            "在解释不常见的自回归失败模式时（如右图直接预测小数 0 . 6 会被拆成多步词表 Token），用浅灰色半透明文字表现『不理想/被弃用』的输出形态。",
        ],
        "quality_score": 9,
        "domains": ["Time-Series", "LLM"],
        "created_at": "2026-11-25T09:17:00Z",
    },
    {
        "src": CACHE_P2 / "gh_FoundationAgents_MetaGPT" / "fig_1.jpg",
        "source_category": "conference",
        "venue": "ICLR",
        "venue_year": 2024,
        "award_or_track": "Oral",
        "paper_title": "MetaGPT: Meta Programming for A Multi-Agent Collaborative Framework",
        "paper_authors": ["Sirui Hong", "Mingchen Zhuge", "Jonathan Chen", "Xiawu Zheng", "Yuheng Cheng", "Ceyao Zhang", "Jinlin Wang", "Zili Wang", "Steven Ka Shing Yau", "Zijuan Lin", "Liyang Zhou", "Chenyu Ran", "Lingfeng Xiao", "Chenglin Wu", "Jürgen Schmidhuber"],
        "external_id": "arxiv:2308.00352",
        "paper_url": "https://arxiv.org/abs/2308.00352",
        "github_url": "https://github.com/FoundationAgents/MetaGPT",
        "license_code": "MIT",
        "access_tier": "open_hd",
        "figure_label": "Figure 2 (SOP Role Hierarchy)",
        "figure_type": "flowchart",
        "layout_topology": "top_to_bottom",
        "visual_styles": ["minimal_line", "flat_card"],
        "caption": "SoftwareCompany multi-agent UML class & SOP role hierarchy showing Boss, ProductManager, Architect, ProjectManager, Engineer, and QA action interfaces.",
        "summary_zh": "ICLR Oral MetaGPT 组织架构图：巧借软件工程标准 UML 类图形式定义 6 类智能体角色及其可执行动作函数（+WritePRD / +WriteDesign / +RunTests）。",
        "summary_en": "UML-style hierarchical role and SOP method diagram for MetaGPT's simulated software company.",
        "design_takeaways": [
            "当你的系统高度结构化、模块化时，不必强行画花哨插画——直接采用淡紫配色标准 UML 类图列出每个模块的输入属性与核心方法，反而显得极度干练严谨。",
        ],
        "quality_score": 8,
        "domains": ["Agent", "Software Engineering", "LLM"],
        "created_at": "2026-11-25T09:16:00Z",
    },
]


def main() -> None:
    DERIV_DIR.mkdir(parents=True, exist_ok=True)
    SEED_IMG_DIR.mkdir(parents=True, exist_ok=True)

    catalog_path = SEED_DIR / "catalog.json"
    existing: list[dict] = json.loads(catalog_path.read_text(encoding="utf-8")) if catalog_path.is_file() else []

    # Keep existing math modeling & custom SVG reference cards, replace any prior entries with same external_id
    imported_ids: set[str] = {item["external_id"] for item in CURATED_GITHUB_ITEMS}
    kept_existing = [row for row in existing if row.get("external_id") not in imported_ids]

    new_records: list[dict] = []
    for item in CURATED_GITHUB_ITEMS:
        src_path: Path = item["src"]
        if not src_path.is_file():
            raise FileNotFoundError(f"Missing cached GitHub image: {src_path}")

        fig_uuid = _stable_uuid(f"{item['external_id']}::{item['figure_label']}")
        paper_uuid = _stable_uuid(item["external_id"])

        swatches, color_family = extract_palette_and_family(src_path, top_k=5)
        thumb_p, hd_p, w, h = create_tiered_derivatives(
            src_image=src_path,
            out_dir=DERIV_DIR,
            file_stem=f"gh_{fig_uuid[:10]}",
            access_tier=item["access_tier"],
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
        new_records.append(rec)
        print(
            f"[IMPORTED] {rec['venue']} {rec['venue_year']} | {rec['figure_type']} | "
            f"palette={rec['color_family']} ({swatches[0].hex}) | paper={rec['paper_url']}"
        )

    # Put real GitHub-imported top-venue figures first, followed by math modeling & vector reference seeds
    merged = new_records + kept_existing
    catalog_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSuccessfully updated catalog.json! Total figures in gallery: {len(merged)} ({len(new_records)} real GitHub figures + {len(kept_existing)} seed figures).")


if __name__ == "__main__":
    main()
