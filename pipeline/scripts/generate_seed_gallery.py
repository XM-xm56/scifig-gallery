from __future__ import annotations

import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
SEED_DIR = ROOT_DIR / "web" / "public" / "seed"
IMG_DIR = SEED_DIR / "images"


def _svg_header(w: int, h: int, bg: str = "#FFFFFF") -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif">
  <defs>
    <marker id="arrow-dark" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#334155"/>
    </marker>
    <marker id="arrow-blue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#1D4ED8"/>
    </marker>
    <marker id="arrow-orange" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#EA580C"/>
    </marker>
    <marker id="arrow-teal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#0F766E"/>
    </marker>
    <pattern id="diag-hatch" width="8" height="8" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
      <line x1="0" y1="0" x2="0" y2="8" stroke="#94A3B8" stroke-width="1.5"/>
    </pattern>
  </defs>
  <rect width="{w}" height="{h}" rx="12" fill="{bg}"/>
"""


def svg_cvpr_motivation() -> str:
    w, h = 920, 620
    return (
        _svg_header(w, h, "#FFFFFF")
        + """
  <!-- Top Subfigure (a): Existing Cascaded Paradigm -->
  <rect x="28" y="26" width="864" height="248" rx="12" fill="#FFF7ED" stroke="#FDBA74" stroke-width="1.8" stroke-dasharray="6 4"/>
  <rect x="44" y="42" width="290" height="28" rx="6" fill="#FEE2E2"/>
  <text x="58" y="61" font-size="13" font-weight="700" fill="#B91C1C">(a) Prior Cascaded Pipeline: Error Accumulation</text>

  <rect x="56" y="96" width="150" height="118" rx="10" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.6"/>
  <text x="131" y="138" text-anchor="middle" font-size="13" font-weight="600" fill="#1E293B">Sparse RGB-D</text>
  <text x="131" y="160" text-anchor="middle" font-size="11" fill="#64748B">Noisy Depth Prior</text>
  <rect x="82" y="175" width="98" height="22" rx="4" fill="#F1F5F9"/>
  <text x="131" y="190" text-anchor="middle" font-size="10" fill="#475569">B × 4 × H × W</text>

  <line x1="208" y1="155" x2="268" y2="155" stroke="#334155" stroke-width="2.2" marker-end="url(#arrow-dark)"/>

  <rect x="274" y="96" width="186" height="118" rx="10" fill="#FEF2F2" stroke="#F87171" stroke-width="1.8"/>
  <text x="367" y="135" text-anchor="middle" font-size="13" font-weight="700" fill="#991B1B">Stage 1: Frozen 2D</text>
  <text x="367" y="156" text-anchor="middle" font-size="12" fill="#B91C1C">Feature Detachment</text>
  <text x="367" y="186" text-anchor="middle" font-size="11" font-weight="600" fill="#DC2626">✗ Geometry Drift</text>

  <line x1="462" y1="155" x2="532" y2="155" stroke="#DC2626" stroke-width="2.2" stroke-dasharray="5 3" marker-end="url(#arrow-orange)"/>
  <text x="497" y="142" text-anchor="middle" font-size="10" font-weight="700" fill="#DC2626"> Misaligned</text>

  <rect x="538" y="96" width="174" height="118" rx="10" fill="#FEF2F2" stroke="#F87171" stroke-width="1.8"/>
  <text x="625" y="136" text-anchor="middle" font-size="13" font-weight="700" fill="#991B1B">Stage 2: Voxel Head</text>
  <text x="625" y="160" text-anchor="middle" font-size="11" fill="#7F1D1D">Boundary Blur</text>

  <rect x="744" y="108" width="124" height="94" rx="10" fill="#FEE2E2" stroke="#EF4444" stroke-width="1.6"/>
  <text x="806" y="148" text-anchor="middle" font-size="12" font-weight="700" fill="#991B1B">41.2 mIoU</text>
  <text x="806" y="170" text-anchor="middle" font-size="11" fill="#B91C1C">High Latency</text>

  <!-- Bottom Subfigure (b): Proposed Unified Paradigm -->
  <rect x="28" y="298" width="864" height="294" rx="12" fill="#EFF6FF" stroke="#60A5FA" stroke-width="2"/>
  <rect x="44" y="314" width="356" height="28" rx="6" fill="#DBEAFE"/>
  <text x="58" y="333" font-size="13" font-weight="700" fill="#1E40AF">(b) Ours: End-to-End Dual-Stream Latent Alignment</text>

  <rect x="56" y="376" width="150" height="168" rx="10" fill="#FFFFFF" stroke="#93C5FD" stroke-width="1.8"/>
  <text x="131" y="424" text-anchor="middle" font-size="13" font-weight="700" fill="#1E3A8A">Multi-View +</text>
  <text x="131" y="446" text-anchor="middle" font-size="13" font-weight="700" fill="#1E3A8A">Ray Priors</text>
  <rect x="76" y="472" width="110" height="44" rx="6" fill="#DBEAFE"/>
  <text x="131" y="499" text-anchor="middle" font-size="11" font-weight="600" fill="#1D4ED8">Unified Tokens</text>

  <line x1="208" y1="460" x2="266" y2="460" stroke="#1D4ED8" stroke-width="2.6" marker-end="url(#arrow-blue)"/>

  <rect x="272" y="364" width="416" height="194" rx="12" fill="#1E3A8A"/>
  <text x="480" y="394" text-anchor="middle" font-size="14" font-weight="700" fill="#FFFFFF">Joint Geometry-Semantic Coupling Bottleneck</text>

  <rect x="296" y="414" width="172" height="120" rx="8" fill="#2563EB" stroke="#93C5FD" stroke-width="1.4"/>
  <text x="382" y="454" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF">3D Gaussian Anchor</text>
  <text x="382" y="478" text-anchor="middle" font-size="11" fill="#DBEAFE">Adaptive Density</text>
  <text x="382" y="506" text-anchor="middle" font-size="10" fill="#BFDBFE">Q × K^T / √d</text>

  <rect x="492" y="414" width="172" height="120" rx="8" fill="#EA580C" stroke="#FDBA74" stroke-width="1.4"/>
  <text x="578" y="454" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF">Cross-Modal Gate</text>
  <text x="578" y="478" text-anchor="middle" font-size="11" fill="#FFEDD5">Zero-Drift Feedback</text>
  <text x="578" y="506" text-anchor="middle" font-size="10" fill="#FED7AA">✓ Gradient Shared</text>

  <line x1="690" y1="460" x2="738" y2="460" stroke="#EA580C" stroke-width="2.6" marker-end="url(#arrow-orange)"/>

  <rect x="744" y="388" width="126" height="144" rx="10" fill="#FFFFFF" stroke="#2563EB" stroke-width="2.2"/>
  <rect x="758" y="406" width="98" height="26" rx="5" fill="#DCFCE7"/>
  <text x="807" y="424" text-anchor="middle" font-size="11" font-weight="700" fill="#15803D">✓ +12.6 mIoU</text>
  <text x="807" y="464" text-anchor="middle" font-size="14" font-weight="800" fill="#1E3A8A">53.8 mIoU</text>
  <text x="807" y="488" text-anchor="middle" font-size="11" fill="#EA580C" font-weight="700">3.2× Faster</text>
</svg>"""
    )


def svg_mcm_flowchart() -> str:
    w, h = 780, 960
    return (
        _svg_header(w, h, "#F8FAFC")
        + """
  <rect x="24" y="22" width="732" height="58" rx="10" fill="#1E3A5F"/>
  <text x="390" y="57" text-anchor="middle" font-size="18" font-weight="700" fill="#FFFFFF">Overall Technical Workflow of Our Multi-Stage Modeling Framework</text>

  <!-- Phase I -->
  <rect x="32" y="102" width="716" height="176" rx="12" fill="#FFFFFF" stroke="#64748B" stroke-width="1.6" stroke-dasharray="6 4"/>
  <rect x="32" y="102" width="54" height="176" rx="10" fill="#2B5C8F"/>
  <text x="59" y="190" text-anchor="middle" font-size="13" font-weight="700" fill="#FFFFFF" transform="rotate(-90 59 190)">PHASE I · DATA</text>

  <rect x="112" y="128" width="184" height="124" rx="8" fill="#EFF6FF" stroke="#3B82F6" stroke-width="1.5"/>
  <text x="204" y="166" text-anchor="middle" font-size="13" font-weight="700" fill="#1E3A8A">Multi-Source Fusion</text>
  <text x="204" y="190" text-anchor="middle" font-size="11" fill="#475569">NOAA Grid + Socioeconomic</text>
  <text x="204" y="214" text-anchor="middle" font-size="11" fill="#2563EB">STL Decomposition</text>

  <line x1="298" y1="190" x2="342" y2="190" stroke="#334155" stroke-width="2" marker-end="url(#arrow-dark)"/>

  <rect x="348" y="128" width="176" height="124" rx="8" fill="#EFF6FF" stroke="#3B82F6" stroke-width="1.5"/>
  <text x="436" y="166" text-anchor="middle" font-size="13" font-weight="700" fill="#1E3A8A">Outlier Imputation</text>
  <text x="436" y="190" text-anchor="middle" font-size="11" fill="#475569">MissForest + Kriging</text>
  <text x="436" y="214" text-anchor="middle" font-size="11" fill="#2563EB">Spatial Tensor X_t</text>

  <line x1="526" y1="190" x2="564" y2="190" stroke="#334155" stroke-width="2" marker-end="url(#arrow-dark)"/>

  <rect x="570" y="128" width="154" height="124" rx="8" fill="#E0F2FE" stroke="#0284C7" stroke-width="1.5"/>
  <text x="647" y="166" text-anchor="middle" font-size="13" font-weight="700" fill="#0C4A6E">Entropy-CRITIC</text>
  <text x="647" y="192" text-anchor="middle" font-size="11" fill="#0369A1">Composite Risk</text>
  <text x="647" y="214" text-anchor="middle" font-size="11" font-weight="600" fill="#0284C7">Index Matrix</text>

  <line x1="390" y1="278" x2="390" y2="316" stroke="#1D4ED8" stroke-width="2.6" marker-end="url(#arrow-blue)"/>

  <!-- Phase II -->
  <rect x="32" y="322" width="716" height="224" rx="12" fill="#FFFFFF" stroke="#2B5C8F" stroke-width="2"/>
  <rect x="32" y="322" width="54" height="224" rx="10" fill="#1E3A5F"/>
  <text x="59" y="434" text-anchor="middle" font-size="13" font-weight="700" fill="#FFFFFF" transform="rotate(-90 59 434)">PHASE II · CORE MODELS</text>

  <rect x="112" y="350" width="280" height="168" rx="10" fill="#F0F9FF" stroke="#0284C7" stroke-width="1.8"/>
  <rect x="128" y="364" width="136" height="24" rx="4" fill="#0284C7"/>
  <text x="196" y="381" text-anchor="middle" font-size="11" font-weight="700" fill="#FFFFFF">Task 1 &amp; 2: Dynamics</text>
  <text x="252" y="418" text-anchor="middle" font-size="14" font-weight="700" fill="#0C4A6E">Coupled SDE-Graph Predictor</text>
  <text x="252" y="446" text-anchor="middle" font-size="11" fill="#334155">• Climate Shock Jump-Diffusion</text>
  <text x="252" y="468" text-anchor="middle" font-size="11" fill="#334155">• Regional Spillover Adjacency A_ij</text>
  <text x="252" y="494" text-anchor="middle" font-size="11" font-weight="600" fill="#0284C7">Output: 10-Year Risk Trajectory</text>

  <line x1="394" y1="434" x2="436" y2="434" stroke="#1D4ED8" stroke-width="2.4" marker-end="url(#arrow-blue)"/>

  <rect x="442" y="350" width="282" height="168" rx="10" fill="#FFFBEB" stroke="#D97706" stroke-width="1.8"/>
  <rect x="458" y="364" width="160" height="24" rx="4" fill="#D97706"/>
  <text x="538" y="381" text-anchor="middle" font-size="11" font-weight="700" fill="#FFFFFF">Task 3: Bi-Level Allocation</text>
  <text x="583" y="418" text-anchor="middle" font-size="14" font-weight="700" fill="#78350F">Stochastic MILP + NSGA-III</text>
  <text x="583" y="446" text-anchor="middle" font-size="11" fill="#451A03">• Upper: Min Expected Loss CVaR</text>
  <text x="583" y="468" text-anchor="middle" font-size="11" fill="#451A03">• Lower: Equity Gini ≤ 0.32</text>
  <text x="583" y="494" text-anchor="middle" font-size="11" font-weight="600" fill="#B45309">Output: Pareto Optimal Portfolio</text>

  <line x1="390" y1="546" x2="390" y2="584" stroke="#1D4ED8" stroke-width="2.6" marker-end="url(#arrow-blue)"/>

  <!-- Phase III -->
  <rect x="32" y="590" width="716" height="172" rx="12" fill="#FFFFFF" stroke="#64748B" stroke-width="1.6" stroke-dasharray="6 4"/>
  <rect x="32" y="590" width="54" height="172" rx="10" fill="#3B7A57"/>
  <text x="59" y="676" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF" transform="rotate(-90 59 676)">PHASE III · VERIFY</text>

  <rect x="112" y="616" width="290" height="120" rx="8" fill="#ECFDF5" stroke="#10B981" stroke-width="1.6"/>
  <text x="257" y="654" text-anchor="middle" font-size="13" font-weight="700" fill="#065F46">Sobol Global Sensitivity</text>
  <text x="257" y="680" text-anchor="middle" font-size="11" fill="#047857">10,000× Monte Carlo Perturbations</text>
  <text x="257" y="706" text-anchor="middle" font-size="11" font-weight="600" fill="#059669">First-Order &amp; Total Effect Indices</text>

  <rect x="434" y="616" width="290" height="120" rx="8" fill="#EFF6FF" stroke="#3B82F6" stroke-width="1.6"/>
  <text x="579" y="654" text-anchor="middle" font-size="13" font-weight="700" fill="#1E3A8A">Historical Backtesting (2015–2025)</text>
  <text x="579" y="680" text-anchor="middle" font-size="11" fill="#1D4ED8">3 Case Regions: Florida / Tokyo / Rhine</text>
  <text x="579" y="706" text-anchor="middle" font-size="11" font-weight="600" fill="#2563EB">MAPE = 4.18% (Outperforms ARIMA)</text>

  <line x1="390" y1="762" x2="390" y2="800" stroke="#1D4ED8" stroke-width="2.6" marker-end="url(#arrow-blue)"/>

  <!-- Phase IV -->
  <rect x="32" y="806" width="716" height="124" rx="12" fill="#1E293B"/>
  <text x="390" y="846" text-anchor="middle" font-size="15" font-weight="700" fill="#F8FAFC">PHASE IV · Actionable Policy Memo &amp; Adaptive Trigger Thresholds</text>
  <text x="390" y="878" text-anchor="middle" font-size="12" fill="#93C5FD">Short-Term Emergency Reserve  |  Mid-Term Infrastructure Retrofit  |  Long-Term Risk Pool</text>
  <rect x="250" y="892" width="280" height="24" rx="12" fill="#F59E0B"/>
  <text x="390" y="908" text-anchor="middle" font-size="11" font-weight="700" fill="#1E293B">Deliverable: 2-Page Executive Policy Brief</text>
</svg>"""
    )


def svg_neurips_architecture() -> str:
    w, h = 1040, 520
    return (
        _svg_header(w, h, "#FFFFFF")
        + """
  <rect x="20" y="20" width="1000" height="480" rx="14" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.5"/>
  <text x="44" y="54" font-size="15" font-weight="700" fill="#0F172A">Spatio-Temporal Spectral Graph Diffusion Transformer (ST-SpecDiff)</text>
  <text x="990" y="54" text-anchor="end" font-size="12" font-weight="600" fill="#0F766E">Left → Right End-to-End Architecture</text>

  <!-- Input Block -->
  <rect x="42" y="92" width="166" height="368" rx="12" fill="#FFFFFF" stroke="#94A3B8" stroke-width="1.6"/>
  <text x="125" y="126" text-anchor="middle" font-size="13" font-weight="700" fill="#1E293B">Multivariate Input</text>
  <rect x="62" y="150" width="126" height="82" rx="8" fill="#CCFBF1" stroke="#14B8A6" stroke-width="1.4"/>
  <text x="125" y="186" text-anchor="middle" font-size="12" font-weight="700" fill="#0F766E">Observed Series</text>
  <text x="125" y="208" text-anchor="middle" font-size="11" fill="#115E59">X ∈ R^(B×T×N×C)</text>

  <rect x="62" y="256" width="126" height="82" rx="8" fill="#F3E8FF" stroke="#A855F7" stroke-width="1.4"/>
  <text x="125" y="292" text-anchor="middle" font-size="12" font-weight="700" fill="#6B21A8">Dynamic Graph</text>
  <text x="125" y="314" text-anchor="middle" font-size="11" fill="#581C87">Laplacian L_sym</text>

  <rect x="62" y="362" width="126" height="72" rx="8" fill="#F1F5F9"/>
  <text x="125" y="394" text-anchor="middle" font-size="11" font-weight="600" fill="#334155">Diffusion Step k</text>
  <text x="125" y="414" text-anchor="middle" font-size="10" fill="#64748B">Sinusoidal PosEmb</text>

  <line x1="210" y1="276" x2="258" y2="276" stroke="#0F766E" stroke-width="2.4" marker-end="url(#arrow-teal)"/>

  <!-- Spectral Encoder -->
  <rect x="264" y="92" width="234" height="368" rx="12" fill="#F0FDFA" stroke="#0D9488" stroke-width="2"/>
  <text x="381" y="126" text-anchor="middle" font-size="14" font-weight="700" fill="#115E59">Spectral Tokenization</text>
  <rect x="286" y="150" width="190" height="122" rx="10" fill="#FFFFFF" stroke="#2DD4BF" stroke-width="1.5"/>
  <text x="381" y="186" text-anchor="middle" font-size="12" font-weight="700" fill="#0F766E">Graph Fourier Basis U^T</text>
  <text x="381" y="212" text-anchor="middle" font-size="11" fill="#475569">Low-Freq Trend Filter</text>
  <text x="381" y="236" text-anchor="middle" font-size="11" fill="#0D9488">+ High-Freq Shock Branch</text>

  <rect x="286" y="296" width="190" height="136" rx="10" fill="#134E4A"/>
  <text x="381" y="338" text-anchor="middle" font-size="12" font-weight="700" fill="#CCFBF1">Patchify &amp; Linear Proj</text>
  <text x="381" y="366" text-anchor="middle" font-size="11" fill="#99F6E4">Latent Z_k ∈ R^(B×P×N×d)</text>
  <text x="381" y="398" text-anchor="middle" font-size="10" fill="#5EEAD4">LayerNorm + AdaLN-Zero</text>

  <line x1="500" y1="276" x2="548" y2="276" stroke="#0F766E" stroke-width="2.4" marker-end="url(#arrow-teal)"/>

  <!-- Core Denoising Backbone -->
  <rect x="554" y="92" width="256" height="368" rx="12" fill="#FAF5FF" stroke="#9333EA" stroke-width="2"/>
  <rect x="742" y="104" width="54" height="24" rx="12" fill="#7E22CE"/>
  <text x="769" y="120" text-anchor="middle" font-size="11" font-weight="700" fill="#FFFFFF">× L</text>
  <text x="664" y="126" text-anchor="middle" font-size="14" font-weight="700" fill="#581C87">Dual-Axis DiT Block</text>

  <rect x="578" y="152" width="208" height="86" rx="8" fill="#FFFFFF" stroke="#C084FC" stroke-width="1.5"/>
  <text x="682" y="188" text-anchor="middle" font-size="12" font-weight="700" fill="#6B21A8">Temporal Causal Attention</text>
  <text x="682" y="212" text-anchor="middle" font-size="11" fill="#7E22CE">RoPE Relative Phase</text>

  <rect x="578" y="256" width="208" height="86" rx="8" fill="#FFFFFF" stroke="#C084FC" stroke-width="1.5"/>
  <text x="682" y="292" text-anchor="middle" font-size="12" font-weight="700" fill="#6B21A8">Sparse Spatial Graph Attn</text>
  <text x="682" y="316" text-anchor="middle" font-size="11" fill="#7E22CE">Top-K Eigenvalue Mask</text>

  <rect x="578" y="360" width="208" height="74" rx="8" fill="#6B21A8"/>
  <text x="682" y="394" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF">SwiGLU Feed-Forward</text>
  <text x="682" y="416" text-anchor="middle" font-size="10" fill="#E9D5FF">Residual Gate α · FFN(h)</text>

  <line x1="812" y1="276" x2="854" y2="276" stroke="#334155" stroke-width="2.4" marker-end="url(#arrow-dark)"/>

  <!-- Output Head -->
  <rect x="860" y="92" width="138" height="368" rx="12" fill="#FFFFFF" stroke="#0F766E" stroke-width="2"/>
  <text x="929" y="132" text-anchor="middle" font-size="13" font-weight="700" fill="#0F172A">Probabilistic</text>
  <text x="929" y="152" text-anchor="middle" font-size="13" font-weight="700" fill="#0F172A">Forecast</text>
  <rect x="876" y="186" width="106" height="118" rx="8" fill="#CCFBF1"/>
  <text x="929" y="232" text-anchor="middle" font-size="12" font-weight="700" fill="#0F766E">Denoised X̂_0</text>
  <text x="929" y="258" text-anchor="middle" font-size="10" fill="#115E59">50% / 90% CI</text>
  <text x="929" y="280" text-anchor="middle" font-size="10" fill="#115E59">Uncertainty Band</text>
  <rect x="876" y="334" width="106" height="96" rx="8" fill="#F3E8FF"/>
  <text x="929" y="376" text-anchor="middle" font-size="11" font-weight="700" fill="#6B21A8">L_ELBO + L_spec</text>
  <text x="929" y="400" text-anchor="middle" font-size="10" fill="#581C87">DDIM 10-Step</text>
</svg>"""
    )


def svg_cumcm_cyclic() -> str:
    w, h = 840, 680
    return (
        _svg_header(w, h, "#F6F7F5")
        + """
  <rect x="28" y="24" width="784" height="54" rx="10" fill="#3D5A58"/>
  <text x="420" y="57" text-anchor="middle" font-size="17" font-weight="700" fill="#F8FAFC">双层嵌套启发式搜索与机理微分仿真闭环求解流程（国赛一等奖配色范式）</text>

  <!-- Outer Morandi Frame -->
  <rect x="44" y="102" width="752" height="544" rx="16" fill="#FFFFFF" stroke="#8FA89B" stroke-width="2"/>

  <!-- Top Node -->
  <rect x="250" y="132" width="340" height="96" rx="12" fill="#E6EFEA" stroke="#52796F" stroke-width="2"/>
  <text x="420" y="168" text-anchor="middle" font-size="15" font-weight="700" fill="#2F3E46">外层主问题：自适应混合整数遗传搜索</text>
  <text x="420" y="194" text-anchor="middle" font-size="12" fill="#52796F">编码决策变量 z = (选址拓扑, 调度时序, 功率阈值)</text>
  <text x="420" y="214" text-anchor="middle" font-size="11" fill="#354F52">精英保留 + 邻域模拟退火扰动算子</text>

  <!-- Right Node -->
  <rect x="520" y="298" width="244" height="156" rx="12" fill="#F4EDE4" stroke="#B08968" stroke-width="2"/>
  <text x="642" y="338" text-anchor="middle" font-size="14" font-weight="700" fill="#5C4033">候选方案解码与约束投影</text>
  <text x="642" y="368" text-anchor="middle" font-size="12" fill="#7F5539">• 运动学曲率半径可行域修正</text>
  <text x="642" y="394" text-anchor="middle" font-size="12" fill="#7F5539">• 动态碰撞安全裕度 Δd ≥ d_min</text>
  <text x="642" y="424" text-anchor="middle" font-size="11" font-weight="600" fill="#9C6644">下发控制序列 u(t)</text>

  <!-- Bottom Node -->
  <rect x="240" y="512" width="360" height="104" rx="12" fill="#E8EEF2" stroke="#5C768D" stroke-width="2"/>
  <text x="420" y="548" text-anchor="middle" font-size="15" font-weight="700" fill="#2B3A4A">内层子问题：四阶 Runge-Kutta 机理仿真器</text>
  <text x="420" y="576" text-anchor="middle" font-size="12" fill="#4A6278">求解刚柔耦合常微分方程组 dy/dt = f(y, u(t), θ)</text>
  <text x="420" y="598" text-anchor="middle" font-size="11" fill="#5C768D">输出状态轨迹、能耗积分 E 与末端误差 ε</text>

  <!-- Left Node -->
  <rect x="76" y="298" width="244" height="156" rx="12" fill="#EFE9F4" stroke="#7D6B91" stroke-width="2"/>
  <text x="198" y="338" text-anchor="middle" font-size="14" font-weight="700" fill="#3F334D">罚函数适应度评估与收敛判据</text>
  <text x="198" y="368" text-anchor="middle" font-size="12" fill="#5E4B70">J(z) = w₁·T_total + w₂·E + λ·Φ(ε)</text>
  <text x="198" y="396" text-anchor="middle" font-size="12" fill="#5E4B70">连续 30 代最优改进 &lt; 10⁻⁴ 终止</text>
  <text x="198" y="424" text-anchor="middle" font-size="11" font-weight="600" fill="#7D6B91">更新非支配 Pareto 档案集</text>

  <!-- Center Hub -->
  <circle cx="420" cy="376" r="64" fill="#354F52"/>
  <text x="420" y="370" text-anchor="middle" font-size="13" font-weight="700" fill="#FFFFFF">双层闭环迭代</text>
  <text x="420" y="392" text-anchor="middle" font-size="11" fill="#CAD2C5">t = 1 ... T_max</text>

  <!-- Cyclic Arrows -->
  <path d="M 590 190 Q 650 220 642 292" fill="none" stroke="#334155" stroke-width="2.4" marker-end="url(#arrow-dark)"/>
  <path d="M 642 456 Q 638 538 606 558" fill="none" stroke="#334155" stroke-width="2.4" marker-end="url(#arrow-dark)"/>
  <path d="M 238 558 Q 198 534 198 460" fill="none" stroke="#334155" stroke-width="2.4" marker-end="url(#arrow-dark)"/>
  <path d="M 198 294 Q 198 214 244 188" fill="none" stroke="#334155" stroke-width="2.4" marker-end="url(#arrow-dark)"/>
</svg>"""
    )


def svg_iclr_module() -> str:
    w, h = 760, 740
    return (
        _svg_header(w, h, "#FFFFFF")
        + """
  <rect x="24" y="24" width="712" height="692" rx="16" fill="#FCFCFD" stroke="#E2E8F0" stroke-width="1.8"/>
  <text x="52" y="60" font-size="16" font-weight="700" fill="#1E293B">Gated Sparse MoE &amp; Differential Cross-Attention Module</text>
  <rect x="566" y="38" width="144" height="28" rx="14" fill="#F3E8FF"/>
  <text x="638" y="57" text-anchor="middle" font-size="11" font-weight="700" fill="#7E22CE">ICLR Spotlight</text>

  <!-- Left Sub-panel: Differential Attention -->
  <rect x="48" y="92" width="312" height="590" rx="14" fill="#FDF4FF" stroke="#E9D5FF" stroke-width="1.8"/>
  <text x="204" y="126" text-anchor="middle" font-size="14" font-weight="700" fill="#6B21A8">(a) Differential Attention Head</text>

  <rect x="88" y="156" width="102" height="62" rx="10" fill="#DBEAFE" stroke="#93C5FD" stroke-width="1.5"/>
  <text x="139" y="192" text-anchor="middle" font-size="12" font-weight="700" fill="#1E40AF">Q₁ , K₁</text>

  <rect x="218" y="156" width="102" height="62" rx="10" fill="#FCE7F3" stroke="#F9A8D4" stroke-width="1.5"/>
  <text x="269" y="192" text-anchor="middle" font-size="12" font-weight="700" fill="#9D174D">Q₂ , K₂</text>

  <rect x="88" y="264" width="102" height="56" rx="10" fill="#E0E7FF"/>
  <text x="139" y="297" text-anchor="middle" font-size="12" font-weight="600" fill="#3730A3">Softmax</text>

  <rect x="218" y="264" width="102" height="56" rx="10" fill="#FFE4E6"/>
  <text x="269" y="297" text-anchor="middle" font-size="12" font-weight="600" fill="#9F1239">λ · Softmax</text>

  <circle cx="204" cy="388" r="24" fill="#FEF3C7" stroke="#F59E0B" stroke-width="2"/>
  <text x="204" y="395" text-anchor="middle" font-size="20" font-weight="700" fill="#B45309">⊖</text>
  <text x="204" y="434" text-anchor="middle" font-size="11" fill="#78350F">Cancel Attention Noise</text>

  <rect x="104" y="476" width="200" height="68" rx="10" fill="#DCFCE7" stroke="#86EFAC" stroke-width="1.6"/>
  <text x="204" y="510" text-anchor="middle" font-size="13" font-weight="700" fill="#166534">GroupNorm +Proj(V)</text>
  <text x="204" y="530" text-anchor="middle" font-size="10" fill="#15803D">Sparse Saliency Preserved</text>

  <line x1="139" y1="218" x2="139" y2="260" stroke="#334155" stroke-width="1.8" marker-end="url(#arrow-dark)"/>
  <line x1="269" y1="218" x2="269" y2="260" stroke="#334155" stroke-width="1.8" marker-end="url(#arrow-dark)"/>
  <line x1="139" y1="320" x2="184" y2="372" stroke="#334155" stroke-width="1.8" marker-end="url(#arrow-dark)"/>
  <line x1="269" y1="320" x2="224" y2="372" stroke="#334155" stroke-width="1.8" marker-end="url(#arrow-dark)"/>
  <line x1="204" y1="414" x2="204" y2="472" stroke="#334155" stroke-width="1.8" marker-end="url(#arrow-dark)"/>

  <!-- Right Sub-panel: Shared + Routed MoE -->
  <rect x="396" y="92" width="316" height="590" rx="14" fill="#F0FDF4" stroke="#BBF7D0" stroke-width="1.8"/>
  <text x="554" y="126" text-anchor="middle" font-size="14" font-weight="700" fill="#166534">(b) Fine-Grained Token Router</text>

  <rect x="454" y="156" width="200" height="58" rx="10" fill="#FEF9C3" stroke="#FDE047" stroke-width="1.6"/>
  <text x="554" y="190" text-anchor="middle" font-size="12" font-weight="700" fill="#854D0E">Top-K Router Gate g(x)</text>

  <rect x="420" y="272" width="80" height="128" rx="8" fill="#DBEAFE" stroke="#60A5FA" stroke-width="1.5"/>
  <text x="460" y="330" text-anchor="middle" font-size="11" font-weight="700" fill="#1E40AF">Shared</text>
  <text x="460" y="350" text-anchor="middle" font-size="11" fill="#1D4ED8">Expert</text>

  <rect x="514" y="272" width="80" height="128" rx="8" fill="#FFE4E6" stroke="#FB7185" stroke-width="1.5"/>
  <text x="554" y="330" text-anchor="middle" font-size="11" font-weight="700" fill="#9F1239">Active</text>
  <text x="554" y="350" text-anchor="middle" font-size="11" fill="#BE123C">Expert #2</text>

  <rect x="608" y="272" width="80" height="128" rx="8" fill="#F1F5F9" stroke="#CBD5E1" stroke-width="1.5" stroke-dasharray="4 3"/>
  <text x="648" y="330" text-anchor="middle" font-size="11" font-weight="600" fill="#64748B">Idle</text>
  <text x="648" y="350" text-anchor="middle" font-size="11" fill="#94A3B8">Expert #N</text>

  <circle cx="554" cy="466" r="24" fill="#E0E7FF" stroke="#6366F1" stroke-width="2"/>
  <text x="554" y="473" text-anchor="middle" font-size="20" font-weight="700" fill="#4338CA">⊕</text>

  <rect x="454" y="530" width="200" height="68" rx="10" fill="#E0F2FE" stroke="#7DD3FC" stroke-width="1.6"/>
  <text x="554" y="564" text-anchor="middle" font-size="13" font-weight="700" fill="#0C4A6E">Residual Output h_out</text>
  <text x="554" y="584" text-anchor="middle" font-size="10" fill="#0369A1">Load-Balance Free Bias Update</text>

  <line x1="554" y1="214" x2="460" y2="268" stroke="#334155" stroke-width="1.8" marker-end="url(#arrow-dark)"/>
  <line x1="554" y1="214" x2="554" y2="268" stroke="#EA580C" stroke-width="2" marker-end="url(#arrow-orange)"/>
  <line x1="460" y1="400" x2="534" y2="452" stroke="#334155" stroke-width="1.8" marker-end="url(#arrow-dark)"/>
  <line x1="554" y1="400" x2="554" y2="440" stroke="#EA580C" stroke-width="2" marker-end="url(#arrow-orange)"/>
  <line x1="554" y1="490" x2="554" y2="526" stroke="#334155" stroke-width="1.8" marker-end="url(#arrow-dark)"/>
</svg>"""
    )


def svg_nature_radial() -> str:
    w, h = 860, 660
    return (
        _svg_header(w, h, "#FFFDF9")
        + """
  <text x="430" y="48" text-anchor="middle" font-size="17" font-weight="700" fill="#432818">Integrative Planetary Health &amp; Multi-Modal Risk Attribution Framework</text>
  <text x="430" y="72" text-anchor="middle" font-size="12" fill="#99582A">Nature Portfolio Style · Center-Radial Evidence Synthesis</text>

  <!-- Orbit Rings -->
  <circle cx="430" cy="364" r="228" fill="none" stroke="#E6CCB2" stroke-width="1.6" stroke-dasharray="6 5"/>
  <circle cx="430" cy="364" r="136" fill="#FDE8D7" stroke="#DDA15E" stroke-width="1.8"/>

  <!-- Central Core -->
  <circle cx="430" cy="364" r="88" fill="#9B2226"/>
  <text x="430" y="352" text-anchor="middle" font-size="14" font-weight="700" fill="#FFFFFF">Causal Bayesian</text>
  <text x="430" y="374" text-anchor="middle" font-size="14" font-weight="700" fill="#FFFFFF">Attribution Core</text>
  <text x="430" y="398" text-anchor="middle" font-size="10" fill="#FCD5CE">Posterior P(Y | do(X))</text>

  <!-- 4 Satellite Quadrants -->
  <rect x="64" y="128" width="218" height="122" rx="12" fill="#FFFFFF" stroke="#BC6C25" stroke-width="2"/>
  <rect x="64" y="128" width="218" height="30" rx="10" fill="#BC6C25"/>
  <text x="173" y="148" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF">1. Satellite Remote Sensing</text>
  <text x="173" y="186" text-anchor="middle" font-size="11" fill="#432818">0.1° Aerosol &amp; Albedo</text>
  <text x="173" y="210" text-anchor="middle" font-size="11" fill="#99582A">24-Year Longitudinal Cube</text>

  <rect x="578" y="128" width="218" height="122" rx="12" fill="#FFFFFF" stroke="#CA6702" stroke-width="2"/>
  <rect x="578" y="128" width="218" height="30" rx="10" fill="#CA6702"/>
  <text x="687" y="148" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF">2. Population Biobank</text>
  <text x="687" y="186" text-anchor="middle" font-size="11" fill="#432818">n = 420,000 Cohort</text>
  <text x="687" y="210" text-anchor="middle" font-size="11" fill="#99582A">Proteomic Biomarkers</text>

  <rect x="64" y="476" width="218" height="122" rx="12" fill="#FFFFFF" stroke="#BB3E03" stroke-width="2"/>
  <rect x="64" y="476" width="218" height="30" rx="10" fill="#BB3E03"/>
  <text x="173" y="496" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF">3. Mobility Network</text>
  <text x="173" y="534" text-anchor="middle" font-size="11" fill="#432818">Cross-City OD Flows</text>
  <text x="173" y="558" text-anchor="middle" font-size="11" fill="#99582A">Exposure Dose Matrix</text>

  <rect x="578" y="476" width="218" height="122" rx="12" fill="#FFFFFF" stroke="#606C38" stroke-width="2"/>
  <rect x="578" y="476" width="218" height="30" rx="10" fill="#606C38"/>
  <text x="687" y="496" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF">4. Policy Intervention</text>
  <text x="687" y="534" text-anchor="middle" font-size="11" fill="#283618">Counterfactual Scenarios</text>
  <text x="687" y="558" text-anchor="middle" font-size="11" fill="#606C38">Net Welfare Gain +18%</text>

  <line x1="282" y1="228" x2="356" y2="302" stroke="#9B2226" stroke-width="2.4" marker-end="url(#arrow-orange)"/>
  <line x1="578" y1="228" x2="504" y2="302" stroke="#9B2226" stroke-width="2.4" marker-end="url(#arrow-orange)"/>
  <line x1="282" y1="500" x2="356" y2="426" stroke="#9B2226" stroke-width="2.4" marker-end="url(#arrow-orange)"/>
  <line x1="504" y1="426" x2="578" y2="500" stroke="#334155" stroke-width="2.4" marker-end="url(#arrow-dark)"/>
</svg>"""
    )


def svg_tpami_monochrome() -> str:
    w, h = 960, 440
    return (
        _svg_header(w, h, "#FFFFFF")
        + """
  <rect x="24" y="24" width="912" height="392" rx="8" fill="#FFFFFF" stroke="#1E293B" stroke-width="1.8"/>
  <text x="48" y="58" font-size="15" font-weight="700" fill="#0F172A">IEEE Print-Friendly Grayscale &amp; Hatching Architecture Paradigm</text>
  <text x="912" y="58" text-anchor="end" font-size="11" fill="#475569">100% Legible in B&amp;W Laser Print</text>

  <rect x="48" y="96" width="160" height="276" rx="6" fill="#F8FAFC" stroke="#0F172A" stroke-width="1.6"/>
  <text x="128" y="132" text-anchor="middle" font-size="13" font-weight="700" fill="#0F172A">Raw Point Cloud</text>
  <rect x="68" y="158" width="120" height="184" rx="4" fill="url(#diag-hatch)" stroke="#475569" stroke-width="1.2"/>
  <rect x="82" y="226" width="92" height="44" rx="4" fill="#FFFFFF" stroke="#0F172A" stroke-width="1.2"/>
  <text x="128" y="253" text-anchor="middle" font-size="11" font-weight="700" fill="#0F172A">N × 3 Coords</text>

  <line x1="210" y1="234" x2="268" y2="234" stroke="#0F172A" stroke-width="2.2" marker-end="url(#arrow-dark)"/>

  <rect x="274" y="96" width="268" height="276" rx="6" fill="#F1F5F9" stroke="#0F172A" stroke-width="1.6" stroke-dasharray="7 4"/>
  <text x="408" y="128" text-anchor="middle" font-size="13" font-weight="700" fill="#0F172A">Multi-Scale Octree Backbone</text>
  <rect x="298" y="154" width="220" height="54" rx="4" fill="#FFFFFF" stroke="#0F172A" stroke-width="1.5"/>
  <text x="408" y="186" text-anchor="middle" font-size="12" font-weight="600" fill="#0F172A">Level-1 Sparse Conv (Stride 2)</text>
  <rect x="318" y="226" width="180" height="54" rx="4" fill="#E2E8F0" stroke="#0F172A" stroke-width="1.5"/>
  <text x="408" y="258" text-anchor="middle" font-size="12" font-weight="600" fill="#0F172A">Level-2 Octree Attention</text>
  <rect x="338" y="298" width="140" height="50" rx="4" fill="#0F172A"/>
  <text x="408" y="328" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF">Global Bottleneck</text>

  <line x1="544" y1="234" x2="604" y2="234" stroke="#0F172A" stroke-width="2.2" marker-end="url(#arrow-dark)"/>

  <rect x="610" y="96" width="302" height="276" rx="6" fill="#FFFFFF" stroke="#0F172A" stroke-width="1.8"/>
  <text x="761" y="130" text-anchor="middle" font-size="13" font-weight="700" fill="#0F172A">Dual Implicit Surface Decoder</text>
  <rect x="634" y="158" width="254" height="84" rx="4" fill="#F8FAFC" stroke="#334155" stroke-width="1.4"/>
  <text x="761" y="196" text-anchor="middle" font-size="12" font-weight="700" fill="#0F172A">Signed Distance Field f_SDF(x)</text>
  <text x="761" y="220" text-anchor="middle" font-size="11" fill="#475569">Eikonal Regularizer ||∇f|| = 1</text>

  <rect x="634" y="264" width="254" height="84" rx="4" fill="#1E293B"/>
  <text x="761" y="302" text-anchor="middle" font-size="12" font-weight="700" fill="#FFFFFF">Watertight Mesh Extraction</text>
  <text x="761" y="326" text-anchor="middle" font-size="11" fill="#CBD5E1">Zero-Level Iso-Surface S = {x | f(x)=0}</text>
</svg>"""
    )


def svg_acl_motivation() -> str:
    w, h = 880, 580
    return (
        _svg_header(w, h, "#FFFFFF")
        + """
  <text x="40" y="48" font-size="16" font-weight="700" fill="#0F172A">Why Chain-of-Thought Hallucinates vs. Tree-of-Verification (Ours)</text>

  <!-- Left Column: Naive CoT -->
  <rect x="36" y="76" width="384" height="472" rx="14" fill="#FFF7ED" stroke="#FB923C" stroke-width="1.8"/>
  <rect x="56" y="96" width="244" height="28" rx="6" fill="#FFEDD5"/>
  <text x="70" y="115" font-size="12" font-weight="700" fill="#C2410C">Standard Auto-Regressive CoT</text>

  <rect x="76" y="148" width="304" height="68" rx="8" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.5"/>
  <text x="228" y="180" text-anchor="middle" font-size="12" font-weight="600" fill="#1E293B">Step 1: Correct Premise Retrieval</text>
  <text x="228" y="200" text-anchor="middle" font-size="11" fill="#16A34A">✓ Verified Fact</text>

  <line x1="228" y1="216" x2="228" y2="258" stroke="#334155" stroke-width="2" marker-end="url(#arrow-dark)"/>

  <rect x="76" y="264" width="304" height="84" rx="8" fill="#FEF2F2" stroke="#EF4444" stroke-width="2"/>
  <text x="228" y="298" text-anchor="middle" font-size="12" font-weight="700" fill="#B91C1C">Step 2: Unchecked Arithmetic Leap</text>
  <text x="228" y="324" text-anchor="middle" font-size="11" fill="#DC2626">✗ Subtle Sign Flip (No Rollback!)</text>

  <line x1="228" y1="348" x2="228" y2="394" stroke="#DC2626" stroke-width="2" stroke-dasharray="5 3" marker-end="url(#arrow-orange)"/>

  <rect x="76" y="400" width="304" height="114" rx="8" fill="#FEE2E2" stroke="#EF4444" stroke-width="1.8"/>
  <text x="228" y="446" text-anchor="middle" font-size="13" font-weight="700" fill="#991B1B">Snowballing Hallucination</text>
  <text x="228" y="474" text-anchor="middle" font-size="11" fill="#7F1D1D">Confident Wrong Final Answer</text>

  <!-- Right Column: Ours -->
  <rect x="456" y="76" width="388" height="472" rx="14" fill="#EFF6FF" stroke="#3B82F6" stroke-width="2"/>
  <rect x="476" y="96" width="280" height="28" rx="6" fill="#DBEAFE"/>
  <text x="490" y="115" font-size="12" font-weight="700" fill="#1D4ED8">Ours: Symbolic-Grounded Verifier Tree</text>

  <rect x="524" y="148" width="252" height="62" rx="8" fill="#FFFFFF" stroke="#60A5FA" stroke-width="1.6"/>
  <text x="650" y="184" text-anchor="middle" font-size="12" font-weight="700" fill="#1E3A8A">Root Proposal Generator</text>

  <rect x="480" y="264" width="154" height="84" rx="8" fill="#FEF2F2" stroke="#F87171" stroke-width="1.5" stroke-dasharray="4 3"/>
  <text x="557" y="298" text-anchor="middle" font-size="11" font-weight="700" fill="#B91C1C">Branch A (Pruned)</text>
  <text x="557" y="324" text-anchor="middle" font-size="10" fill="#DC2626">Verifier Score = 0.12</text>

  <rect x="658" y="264" width="164" height="84" rx="8" fill="#1D4ED8"/>
  <text x="740" y="298" text-anchor="middle" font-size="11" font-weight="700" fill="#FFFFFF">Branch B (Accepted)</text>
  <text x="740" y="324" text-anchor="middle" font-size="10" fill="#DBEAFE">Python Sandbox Pass ✓</text>

  <rect x="504" y="404" width="296" height="110" rx="10" fill="#FFFFFF" stroke="#1D4ED8" stroke-width="2"/>
  <text x="652" y="446" text-anchor="middle" font-size="13" font-weight="700" fill="#1E3A8A">✓ Verified Reasoning Trace</text>
  <text x="652" y="474" text-anchor="middle" font-size="11" font-weight="600" fill="#EA580C">+19.4% on MATH-500 &amp; AIME</text>

  <line x1="650" y1="210" x2="564" y2="260" stroke="#94A3B8" stroke-width="1.8" marker-end="url(#arrow-dark)"/>
  <line x1="650" y1="210" x2="736" y2="260" stroke="#1D4ED8" stroke-width="2.4" marker-end="url(#arrow-blue)"/>
  <line x1="740" y1="348" x2="668" y2="400" stroke="#1D4ED8" stroke-width="2.4" marker-end="url(#arrow-blue)"/>
</svg>"""
    )


def build_seed_catalog() -> list[dict]:
    diagrams = [
        {
            "stem": "cvpr26_motivation",
            "svg": svg_cvpr_motivation(),
            "width": 920,
            "height": 620,
            "record": {
                "id": "10101010-1111-4111-8111-000000000001",
                "paper_id": "20202020-1111-4111-8111-000000000001",
                "figure_label": "Figure 1",
                "figure_type": "motivation",
                "layout_topology": "dual_branch_compare",
                "visual_styles": ["flat_card", "tensor_math"],
                "color_palette": [
                    {"hex": "#1E3A8A", "rgb": [30, 58, 138], "ratio": 0.34},
                    {"hex": "#2563EB", "rgb": [37, 99, 235], "ratio": 0.24},
                    {"hex": "#EA580C", "rgb": [234, 88, 12], "ratio": 0.18},
                    {"hex": "#FEE2E2", "rgb": [254, 226, 226], "ratio": 0.14},
                    {"hex": "#DBEAFE", "rgb": [219, 234, 254], "ratio": 0.10},
                ],
                "color_family": "blue_orange",
                "caption": "Figure 1: Comparison between (a) prior two-stage cascaded RGB-D pipelines suffering from geometry drift and (b) our unified dual-stream latent alignment framework achieving +12.6 mIoU.",
                "summary_zh": "上下双栏正反对比动机图：上栏浅橙红虚线框揭示传统级联方案误差累积痛点，下栏深蓝+亮橙突出端到端对齐优势。",
                "summary_en": "Top-vs-bottom paradigm comparison contrasting prior cascaded drift against unified dual-stream alignment.",
                "design_takeaways": [
                    "采用『上抑下扬』双层母框：上半部用低饱和暖红虚线框表达 Baseline 缺陷（✗ 红色痛点锚点），下半部用实线深蓝底框聚焦核心创新模块。",
                    "在最右侧对齐放置定量收益结果卡片（+12.6 mIoU / 3.2× Faster），让审稿人 3 秒内抓到核心贡献。",
                    "主干数据流使用实心粗箭头，问题传递路径使用红色虚线箭头，视觉语义一目了然。",
                ],
                "quality_score": 10,
                "source_category": "conference",
                "venue": "CVPR",
                "venue_year": 2026,
                "award_or_track": "Oral",
                "paper_title": "UniLatent3D: End-to-End Geometry-Semantic Latent Alignment for Sparse Multi-View Scene Understanding",
                "paper_authors": ["Lin Chen", "Yuxuan Wang", "Haozhe Liu", "Kaiming Zhou"],
                "external_id": "arxiv:2602.08412",
                "paper_url": "https://arxiv.org/abs/2403.00001",
                "license_code": "CC-BY-4.0",
                "access_tier": "open_hd",
                "domains": ["CV", "3D Vision", "Multimodal"],
                "created_at": "2026-11-20T10:00:00Z",
            },
        },
        {
            "stem": "mcm26_flowchart",
            "svg": svg_mcm_flowchart(),
            "width": 780,
            "height": 960,
            "record": {
                "id": "10101010-2222-4222-8222-000000000002",
                "paper_id": "20202020-2222-4222-8222-000000000002",
                "figure_label": "Figure 1 (Our Work)",
                "figure_type": "flowchart",
                "layout_topology": "top_to_bottom",
                "visual_styles": ["flat_card", "minimal_line"],
                "color_palette": [
                    {"hex": "#1E3A5F", "rgb": [30, 58, 95], "ratio": 0.32},
                    {"hex": "#0284C7", "rgb": [2, 132, 199], "ratio": 0.26},
                    {"hex": "#D97706", "rgb": [217, 119, 6], "ratio": 0.16},
                    {"hex": "#10B981", "rgb": [16, 185, 129], "ratio": 0.14},
                    {"hex": "#EFF6FF", "rgb": [239, 246, 255], "ratio": 0.12},
                ],
                "color_family": "academic_blue",
                "caption": "Figure 1: Overall technical roadmap of our four-phase stochastic risk attribution and bi-level resource allocation model for MCM Problem E.",
                "summary_zh": "美赛 O 奖经典四阶段纵向总流程图（Our Work）：左侧竖排阶段色标条统一对齐，内部横向展开数据处理、核心双模型、灵敏度验证与政策备忘录。",
                "summary_en": "Four-phase top-to-bottom MCM O-Prize workflow with vertical phase side-banners and parallel task sub-cards.",
                "design_takeaways": [
                    "美赛论文『Our Work』黄金构图：左侧统一设置 54px 宽竖向旋转色标（PHASE I ~ IV），使整页纵向大图层次极度工整。",
                    "Phase II 核心建模层用实线粗框与双色标签区分 Task 1/2 预测模型与 Task 3 双层规划模型，每个模块底部明确写出 Output 交付物。",
                    "底部用深色横幅收束全文落脚点（Executive Policy Brief），体现数模评委最看重的『模型服务于现实决策』闭环。",
                ],
                "quality_score": 10,
                "source_category": "math_modeling",
                "venue": "MCM/ICM (美赛)",
                "venue_year": 2026,
                "award_or_track": "O-Prize",
                "paper_title": "Climate-Resilient Sovereign Infrastructure Portfolio: A Coupled SDE-Graph and Stochastic Bi-Level Optimization Approach",
                "paper_authors": ["Team #2610482"],
                "external_id": "mcm:2026:problem-e-2610482",
                "paper_url": "https://www.comap.com/contests/mcm-icm",
                "license_code": "copyrighted",
                "access_tier": "restricted_preview",
                "domains": ["Optimization", "Time-Series", "Risk Modeling"],
                "created_at": "2026-11-19T14:30:00Z",
            },
        },
        {
            "stem": "neurips25_arch",
            "svg": svg_neurips_architecture(),
            "width": 1040,
            "height": 520,
            "record": {
                "id": "10101010-3333-4333-8333-000000000003",
                "paper_id": "20202020-3333-4333-8333-000000000003",
                "figure_label": "Figure 2",
                "figure_type": "architecture",
                "layout_topology": "left_to_right",
                "visual_styles": ["flat_card", "tensor_math"],
                "color_palette": [
                    {"hex": "#0F766E", "rgb": [15, 118, 110], "ratio": 0.31},
                    {"hex": "#7E22CE", "rgb": [126, 34, 206], "ratio": 0.27},
                    {"hex": "#134E4A", "rgb": [19, 78, 74], "ratio": 0.16},
                    {"hex": "#CCFBF1", "rgb": [204, 251, 241], "ratio": 0.14},
                    {"hex": "#F3E8FF", "rgb": [243, 232, 255], "ratio": 0.12},
                ],
                "color_family": "teal_purple",
                "caption": "Figure 2: Overall architecture of ST-SpecDiff. Multivariate series and dynamic graph Laplacians are tokenized in the spectral domain before entering L stacked Dual-Axis DiT blocks.",
                "summary_zh": "顶会通栏左→右模型总框架图：青绿（频域编码器）与紫罗兰（扩散 Transformer 主干）双主色分区，显式标注每步张量维度变化。",
                "summary_en": "Full-width left-to-right neural architecture pairing teal spectral tokenization with purple Dual-Axis DiT blocks.",
                "design_takeaways": [
                    "通栏双列宽图（宽高比 2:1）最适合放在顶会第 3 页顶部（figure* 环境），四个等高圆角容器保证上下边缘严格水平对齐。",
                    "青绿与紫罗兰色系既避开了审美疲劳的传统红蓝，又天然形成『前端特征提取 vs. 主干迭代去噪』的功能边界，右上角用胶囊徽章标注堆叠层数『× L』。",
                    "在关键连接处直接标注张量形状 X ∈ R^(B×T×N×C) → Z_k ∈ R^(B×P×N×d)，大幅提升方法可复现性与专业感。",
                ],
                "quality_score": 9,
                "source_category": "conference",
                "venue": "NeurIPS",
                "venue_year": 2025,
                "award_or_track": "Spotlight",
                "paper_title": "ST-SpecDiff: Spectral Graph Diffusion Transformers for Probabilistic Spatio-Temporal Forecasting",
                "paper_authors": ["Zihan Xu", "Mengdi Zhang", "Siyuan Liang"],
                "external_id": "arxiv:2510.19304",
                "paper_url": "https://arxiv.org/abs/2310.00001",
                "license_code": "CC-BY-4.0",
                "access_tier": "open_hd",
                "domains": ["Time-Series", "Graph", "Diffusion"],
                "created_at": "2026-11-18T09:15:00Z",
            },
        },
        {
            "stem": "cumcm25_cyclic",
            "svg": svg_cumcm_cyclic(),
            "width": 840,
            "height": 680,
            "record": {
                "id": "10101010-4444-4444-8444-000000000004",
                "paper_id": "20202020-4444-4444-8444-000000000004",
                "figure_label": "图 3",
                "figure_type": "flowchart",
                "layout_topology": "cyclic_iterative",
                "visual_styles": ["flat_card", "tensor_math"],
                "color_palette": [
                    {"hex": "#354F52", "rgb": [53, 79, 82], "ratio": 0.28},
                    {"hex": "#52796F", "rgb": [82, 121, 111], "ratio": 0.24},
                    {"hex": "#B08968", "rgb": [176, 137, 104], "ratio": 0.18},
                    {"hex": "#5C768D", "rgb": [92, 118, 141], "ratio": 0.16},
                    {"hex": "#7D6B91", "rgb": [125, 107, 145], "ratio": 0.14},
                ],
                "color_family": "morandi",
                "caption": "图 3：外层自适应混合整数遗传搜索与内层四阶 Runge-Kutta 刚柔耦合微分方程数值仿真双层闭环求解算法流程图。",
                "summary_zh": "国赛一等奖莫兰迪配色循环迭代流程图：适用于『启发式优化器 ⇄ 物理机理仿真器』上下层双向耦合求解问题。",
                "summary_en": "Morandi-toned cyclic bi-level optimization flowchart coupling outer meta-heuristics with inner ODE simulation.",
                "design_takeaways": [
                    "数学建模中遇到『没有显式目标函数、必须靠微分方程仿真算适应度』的赛题（如国赛 A 题物理题），用四向环形闭环图比单向竖排流程图更能凸显双层耦合思想。",
                    "豆沙绿、暖驼棕、雾霾蓝、灰紫组成的低饱和莫兰迪色板沉稳耐看，彻底告别刺眼的高饱和纯红纯绿。",
                    "在四个节点中分别嵌入决策编码向量 z、不等式安全约束 Δd、微分方程组与罚函数公式 J(z)，做到图文数学符号一致。",
                ],
                "quality_score": 9,
                "source_category": "math_modeling",
                "venue": "CUMCM (国赛)",
                "venue_year": 2025,
                "award_or_track": "国一",
                "paper_title": "基于刚柔耦合动力学仿真与双层混合启发式优化的复杂构件协同控制模型",
                "paper_authors": ["全国一等奖代表队"],
                "external_id": "cumcm:2025:problem-a-019",
                "paper_url": "https://www.mcm.edu.cn/",
                "license_code": "copyrighted",
                "access_tier": "restricted_preview",
                "domains": ["Optimization", "Physics/ODE", "Control"],
                "created_at": "2026-11-17T16:40:00Z",
            },
        },
        {
            "stem": "iclr26_module",
            "svg": svg_iclr_module(),
            "width": 760,
            "height": 740,
            "record": {
                "id": "10101010-5555-4555-8555-000000000005",
                "paper_id": "20202020-5555-4555-8555-000000000005",
                "figure_label": "Figure 3",
                "figure_type": "module",
                "layout_topology": "multi_panel_grid",
                "visual_styles": ["flat_card", "tensor_math"],
                "color_palette": [
                    {"hex": "#DBEAFE", "rgb": [219, 234, 254], "ratio": 0.24},
                    {"hex": "#FCE7F3", "rgb": [252, 231, 243], "ratio": 0.22},
                    {"hex": "#DCFCE7", "rgb": [220, 252, 231], "ratio": 0.20},
                    {"hex": "#FEF3C7", "rgb": [254, 243, 199], "ratio": 0.18},
                    {"hex": "#7E22CE", "rgb": [126, 34, 206], "ratio": 0.16},
                ],
                "color_family": "pastel",
                "caption": "Figure 3: Micro-architecture of (a) Differential Cross-Attention Head canceling common-mode attention noise and (b) Shared-plus-Routed Fine-Grained MoE FFN.",
                "summary_zh": "ICLR 柔和马卡龙色系算子细节图：左右双子图并列拆解注意力头与稀疏专家路由内部张量运算（⊖ 差分消噪与 ⊕ 残差聚合）。",
                "summary_en": "Pastel two-panel operator micro-architecture detailing Differential Attention and Fine-Grained MoE routing.",
                "design_takeaways": [
                    "绘制神经网络子模块细节图（Module Zoom-in）时，高明度马卡龙浅底色（淡粉、薄荷绿、奶油黄、冰蓝）能确保黑色/深色数学符号拥有最高对比度。",
                    "用虚线浅灰卡片直观表示『未激活稀疏专家（Idle Expert）』，用橙色高亮箭头表示 Top-K 激活路由路径，无需冗长文字解释稀疏激活。",
                    "逐元素算子（⊕ 相加、⊖ 差分）统一采用圆形节点，线性变换与归一化层统一采用圆角矩形，遵循 Transformer 绘图通用视觉语法。",
                ],
                "quality_score": 9,
                "source_category": "conference",
                "venue": "ICLR",
                "venue_year": 2026,
                "award_or_track": "Spotlight",
                "paper_title": "DiffMoE: Noise-Canceling Differential Attention Meets Fine-Grained Expert Routing",
                "paper_authors": ["Yifan Gu", "Tianyu He", "Qianqian Xie"],
                "external_id": "arxiv:2601.11209",
                "paper_url": "https://openreview.net/",
                "license_code": "CC-BY-4.0",
                "access_tier": "open_hd",
                "domains": ["NLP", "LLM Architecture"],
                "created_at": "2026-11-16T11:20:00Z",
            },
        },
        {
            "stem": "nature_radial",
            "svg": svg_nature_radial(),
            "width": 860,
            "height": 660,
            "record": {
                "id": "10101010-6666-4666-8666-000000000006",
                "paper_id": "20202020-6666-4666-8666-000000000006",
                "figure_label": "Fig. 1",
                "figure_type": "architecture",
                "layout_topology": "center_radial",
                "visual_styles": ["flat_card", "icon_rich"],
                "color_palette": [
                    {"hex": "#9B2226", "rgb": [155, 34, 38], "ratio": 0.30},
                    {"hex": "#BC6C25", "rgb": [188, 108, 37], "ratio": 0.24},
                    {"hex": "#606C38", "rgb": [96, 108, 56], "ratio": 0.18},
                    {"hex": "#DDA15E", "rgb": [221, 161, 94], "ratio": 0.16},
                    {"hex": "#FDE8D7", "rgb": [253, 232, 215], "ratio": 0.12},
                ],
                "color_family": "warm_earth",
                "caption": "Fig. 1 | Integrative study design combining 24-year satellite remote sensing, population biobank proteomics, mobility flows, and counterfactual policy attribution.",
                "summary_zh": "Nature 子刊暖棕大地色系中心辐射研究框架图：以因果贝叶斯归因引擎为圆心，四角汇聚遥感、队列组学、人口流动与政策反事实推演。",
                "summary_en": "Nature-style warm earth-tone center-radial study design synthesizing four multi-modal evidence pillars.",
                "design_takeaways": [
                    "交叉学科顶刊与美赛 E/F 题（环境/公共卫生/可持续发展）极佳模板：当存在 4 个以上并行异构数据源汇聚到一个核心模型时，同心圆环+四角卫星卡比硬排成一列更紧凑平衡。",
                    "深绯红、赭石棕、橄榄绿与米杏底色构成的暖大地色系极具 Nature / Science 综合子刊质感。",
                    "每个卫星卡片顶部采用深色标题楣条统一编号（1~4），下方列出样本规模（n = 420,000）与时空分辨率，快速建立数据可信度。",
                ],
                "quality_score": 9,
                "source_category": "journal",
                "venue": "Nature Communications",
                "venue_year": 2025,
                "award_or_track": "Featured",
                "paper_title": "Global Attribution of Multi-Decadal Environmental Exposure Risks via Causal Multi-Modal Synthesis",
                "paper_authors": ["Elena Rostova", "Mingyu Li", "David K. Patel"],
                "external_id": "doi:10.1038/s41467-025-99001-x",
                "paper_url": "https://www.nature.com/ncomms/",
                "license_code": "CC-BY-4.0",
                "access_tier": "open_hd",
                "domains": ["Sustainability", "Causal Inference", "Biomedicine"],
                "created_at": "2026-11-15T08:00:00Z",
            },
        },
        {
            "stem": "tpami_mono",
            "svg": svg_tpami_monochrome(),
            "width": 960,
            "height": 440,
            "record": {
                "id": "10101010-7777-4777-8777-000000000007",
                "paper_id": "20202020-7777-4777-8777-000000000007",
                "figure_label": "Fig. 2",
                "figure_type": "architecture",
                "layout_topology": "left_to_right",
                "visual_styles": ["minimal_line", "tensor_math"],
                "color_palette": [
                    {"hex": "#0F172A", "rgb": [15, 23, 42], "ratio": 0.34},
                    {"hex": "#334155", "rgb": [51, 65, 85], "ratio": 0.24},
                    {"hex": "#94A3B8", "rgb": [148, 163, 184], "ratio": 0.18},
                    {"hex": "#E2E8F0", "rgb": [226, 232, 240], "ratio": 0.14},
                    {"hex": "#F8FAFC", "rgb": [248, 250, 252], "ratio": 0.10},
                ],
                "color_family": "monochrome",
                "caption": "Fig. 2. Overview of our multi-scale octree sparse convolutional backbone and dual implicit signed distance decoder.",
                "summary_zh": "IEEE 顶刊极简黑白灰+斜线纹理框架图：依靠 4 级灰阶明度梯度、45° 剖面斜线填充与虚实边框区分层级，黑白打印依然 100% 清晰。",
                "summary_en": "IEEE print-friendly monochrome architecture leveraging 4-level grayscale hierarchy and diagonal hatch fills.",
                "design_takeaways": [
                    "投递传统工科/IEEE Trans 期刊或纸质评审竞赛时的零翻车方案：不用彩色而改用『纯白 → 浅灰 → 45°斜线纹理 → 深炭黑反白字』拉开四级视觉权重。",
                    "多尺度特征金字塔（Level 1 → Level 2 → Bottleneck）通过卡片宽度阶梯式收窄直观暗示空间分辨率下采样过程。",
                ],
                "quality_score": 8,
                "source_category": "journal",
                "venue": "IEEE TPAMI",
                "venue_year": 2025,
                "award_or_track": None,
                "paper_title": "OctreeSDF: Scalable Neural Implicit Surface Reconstruction from Unoriented Point Clouds",
                "paper_authors": ["Wenbo Zhao", "Jiaqi Sun", "Ruihang Zhang"],
                "external_id": "doi:10.1109/TPAMI.2025.0001234",
                "paper_url": "https://ieeexplore.ieee.org/",
                "license_code": "copyrighted",
                "access_tier": "restricted_preview",
                "domains": ["CV", "3D Geometry"],
                "created_at": "2026-11-14T12:10:00Z",
            },
        },
        {
            "stem": "acl25_motivation",
            "svg": svg_acl_motivation(),
            "width": 880,
            "height": 580,
            "record": {
                "id": "10101010-8888-4888-8888-000000000008",
                "paper_id": "20202020-8888-4888-8888-000000000008",
                "figure_label": "Figure 1",
                "figure_type": "motivation",
                "layout_topology": "dual_branch_compare",
                "visual_styles": ["flat_card", "minimal_line"],
                "color_palette": [
                    {"hex": "#1D4ED8", "rgb": [29, 78, 216], "ratio": 0.33},
                    {"hex": "#EF4444", "rgb": [239, 68, 68], "ratio": 0.23},
                    {"hex": "#FB923C", "rgb": [251, 146, 60], "ratio": 0.18},
                    {"hex": "#DBEAFE", "rgb": [219, 234, 254], "ratio": 0.14},
                    {"hex": "#FFF7ED", "rgb": [255, 247, 237], "ratio": 0.12},
                ],
                "color_family": "blue_orange",
                "caption": "Figure 1: Left: Standard autoregressive Chain-of-Thought suffers from snowballing hallucination after a single arithmetic slip. Right: Our Symbolic-Grounded Verifier Tree prunes erroneous branches early.",
                "summary_zh": "ACL 单栏/双栏兼容的左右并列对比动机图：左列展示单链推理一步算错导致雪球式幻觉，右列展示验证树剪枝纠错机制。",
                "summary_en": "Left-vs-right motivation diagram contrasting linear CoT snowballing errors against sandbox-verified tree pruning.",
                "design_takeaways": [
                    "左右双列对称构图非常适合放到论文首页右上角（占半页或单栏），与摘要配合在第一页直接立住故事逻辑（Storytelling）。",
                    "被剪枝淘汰的推理分支采用『浅红底+虚线边框』弱化视觉权重，通过验证的主路径采用『高饱和深蓝实心块+实线粗箭头』强化正确推理轨迹。",
                ],
                "quality_score": 9,
                "source_category": "conference",
                "venue": "ACL",
                "venue_year": 2025,
                "award_or_track": "Oral",
                "paper_title": "Tree-of-Verification: Grounding Multi-Step Mathematical Reasoning with Lightweight Symbolic Sandboxes",
                "paper_authors": ["Shuyu Lin", "Bowen Chen", "Xinyu Zhou"],
                "external_id": "arxiv:2505.04921",
                "paper_url": "https://aclanthology.org/",
                "license_code": "CC-BY-4.0",
                "access_tier": "open_hd",
                "domains": ["NLP", "Reasoning", "Agent"],
                "created_at": "2026-11-13T18:00:00Z",
            },
        },
    ]

    IMG_DIR.mkdir(parents=True, exist_ok=True)
    catalog: list[dict] = []

    for item in diagrams:
        stem = item["stem"]
        svg_text = item["svg"]
        rec = dict(item["record"])
        rec["width"] = item["width"]
        rec["height"] = item["height"]

        thumb_file = IMG_DIR / f"{stem}_thumb.svg"
        thumb_file.write_text(svg_text, encoding="utf-8")
        rec["thumb_url"] = f"/seed/images/{stem}_thumb.svg"

        if rec["access_tier"] == "open_hd":
            hd_file = IMG_DIR / f"{stem}_hd.svg"
            hd_file.write_text(svg_text, encoding="utf-8")
            rec["hd_url"] = f"/seed/images/{stem}_hd.svg"
        else:
            rec["hd_url"] = None

        catalog.append(rec)

    catalog_path = SEED_DIR / "catalog.json"
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Generated {len(catalog)} vector academic diagrams -> {catalog_path}")
    return catalog


if __name__ == "__main__":
    build_seed_catalog()
