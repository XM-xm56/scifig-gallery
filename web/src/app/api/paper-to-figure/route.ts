import { NextResponse } from "next/server";
import type {
  ArrowKind,
  ContainerShapeKind,
  DashKind,
  FontFamilyKind,
  ReconstructedContainer,
  ReconstructedConnector,
  ReconstructedPatch,
  ReconstructedScene,
  ReconstructedText,
} from "@/lib/reconstruct-core";
import {
  compileChartToPrimitives,
  type ScientificChartSpec,
} from "@/lib/chart-vectorizer";
import {
  coerceMessageContentToString,
  parseAndRepairJsonObject,
} from "@/lib/json-repair";

export type StudioFigureRole =
  | "motivation"
  | "flowchart"
  | "architecture"
  | "results";

export interface EmbeddedFigureMeta {
  index: number;
  label: string;
  caption: string;
  aspectRatio: number;
}

const VALID_SHAPES = new Set<ContainerShapeKind>([
  "roundRect",
  "rect",
  "ellipse",
  "diamond",
  "trapezoid",
  "parallelogram",
  "cuboid",
  "hexagon",
  "cylinder",
]);

function clamp(v: number, lo: number, hi: number): number {
  if (!Number.isFinite(v)) return lo;
  return Math.max(lo, Math.min(hi, v));
}

function normHex(h: unknown, fallback = "#1E293B"): string {
  if (typeof h !== "string") return fallback;
  const s = h.trim().replace(/^#/, "");
  if (/^[0-9A-Fa-f]{6}$/.test(s)) return `#${s.toUpperCase()}`;
  if (/^[0-9A-Fa-f]{3}$/.test(s)) {
    return `#${s
      .split("")
      .map((c) => c + c)
      .join("")
      .toUpperCase()}`;
  }
  return fallback;
}

function hexLum(hex: string): number {
  const s = normHex(hex, "#FFFFFF").slice(1);
  const r = parseInt(s.slice(0, 2), 16);
  const g = parseInt(s.slice(2, 4), 16);
  const b = parseInt(s.slice(4, 6), 16);
  return 0.299 * r + 0.587 * g + 0.114 * b;
}

function relativeLum(hex: string): number {
  const s = normHex(hex, "#FFFFFF").slice(1);
  const toLin = (ch: number) => {
    const c = ch / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return (
    0.2126 * toLin(parseInt(s.slice(0, 2), 16)) +
    0.7152 * toLin(parseInt(s.slice(2, 4), 16)) +
    0.0722 * toLin(parseInt(s.slice(4, 6), 16))
  );
}

function wcagContrast(hexA: string, hexB: string): number {
  const la = relativeLum(hexA);
  const lb = relativeLum(hexB);
  const hi = Math.max(la, lb);
  const lo = Math.min(la, lb);
  return (hi + 0.05) / (lo + 0.05);
}

function snapWaypointsSmart(
  pts: [number, number][],
  forceOrtho: boolean
): [number, number][] {
  if (pts.length < 2) return pts;
  const out: [number, number][] = pts.map(([x, y]) => [
    clamp(Math.round(x), 8, 992),
    clamp(Math.round(y), 8, 992),
  ]);
  for (let i = 1; i < out.length; i++) {
    const [px, py] = out[i - 1];
    const [cx, cy] = out[i];
    const dx = Math.abs(cx - px);
    const dy = Math.abs(cy - py);
    if (forceOrtho) {
      const thresh = 24;
      if (dy <= thresh && dx > dy * 2.2) {
        out[i][1] = py;
      } else if (dx <= thresh && dy > dx * 2.2) {
        out[i][0] = px;
      } else if (dx > thresh && dy > thresh) {
        out.splice(i, 0, [cx, py]);
        i++;
      }
    } else {
      // Preserve true diagonals (graph / MLP / skip branches); only snap < ~3.5 deg
      if (dy <= 4 && dx > dy * 16) {
        out[i][1] = py;
      } else if (dx <= 4 && dy > dx * 16) {
        out[i][0] = px;
      }
    }
  }
  return out;
}

function normShape(s: unknown): ContainerShapeKind {
  if (typeof s === "string" && VALID_SHAPES.has(s as ContainerShapeKind)) {
    return s as ContainerShapeKind;
  }
  if (s === "circle" || s === "oval") return "ellipse";
  if (s === "cube" || s === "box3d") return "cuboid";
  return "roundRect";
}

function buildTopologyGuidance(topology: string): string {
  switch (topology) {
    case "backbone-zoom":
      return `TOPOLOGY PREFERENCE: ASYMMETRIC MAIN BACKBONE + SIDE MICRO-MODULE ZOOM-IN (like NeurIPS VMamba / IEEE TGRS SpectralFormer)
- Allocate ~65% left area [x: 18..675] to the end-to-end architecture / multi-stage flow (varying box widths & heights by semantic importance, e.g. thin vertical stem strip + wide stage blocks + bottom input sequence).
- Draw a vertical dashed divider OR diverging dotted zoom-in projection lines to the right ~30% area [x: 705..982], which magnifies the paper's SINGLE MOST NOVEL internal operator block (with circular "+"/"×"/"⊗" operators, Q/K/V smooth trifurcation curves, and orthogonal residual skip connections)!`;
    case "dual-branch-cross":
      return `TOPOLOGY PREFERENCE: MULTI-BRANCH / DUAL-STREAM ENCODING + CROSS-FUSION + MULTI-TASK HEADS (like CVPR / AAAI / ACL)
- Split the left/middle vertically into 2 or 3 parallel semantic streams (e.g., upper & lower modality/view branches of DIFFERENT complexity, NOT identical boxes) feeding into a central Cross-Attention / Fusion hub (with circular "⊕"/"⊗" or diamond gating node), then fanning out diagonally/orthogonally to multi-objective loss heads or prediction panels on the right.`;
    case "encoder-decoder-skip":
      return `TOPOLOGY PREFERENCE: HIERARCHICAL ENCODER-DECODER / PYRAMID WITH SKIP ARCS (like CVPR / MICCAI / Nature Methods)
- Use tapered 3D feature slabs ("cuboid" / "parallelogram") or progressively narrower/wider "trapezoid" stages showing spatial downsampling -> bottleneck -> upsampling, bridged by clean overhead smooth "curve" or "elbow" skip connections and a compact side quantitative/loss summary.`;
    case "asymmetric-teaser":
      return `TOPOLOGY PREFERENCE: ASYMMETRIC PAGE-1 RESEARCH TEASER (like Nature / ICLR / CVPR Highlight)
- Do NOT force 3 equal columns! Tailor proportions to the paper's story: e.g., top-left compact bottleneck schematic + bottom-left mathematical intuition -> wide central mechanism centerpiece with rich operators/curves -> right-side real quantitative "charts" (or embedded subfigures) showing clear SOTA gain.`;
    case "iterative-loop":
      return `TOPOLOGY PREFERENCE: CLOSED-LOOP ITERATIVE OPTIMIZATION / FEEDBACK SYSTEM (like Nature / NeurIPS RL / Control / MCM O-Prize)
- Place the core iterative cycle prominently with curved feedback arcs ("curve") and dashed loss/gradient return paths, decision diamonds ("diamond"), shared database/memory cylinders ("cylinder"), and a dedicated evaluation/convergence plot panel.`;
    case "auto-adaptive":
    default:
      return `TOPOLOGY PREFERENCE: CONTENT-DRIVEN ORGANIC TOP-VENUE COMPOSITION (AUTO-ADAPTIVE — ANTI-COOKIE-CUTTER!)
- STRICTLY FORBIDDEN: Do NOT default to a rigid, monotonous "3 equal-width vertical columns × 3 stacked boxes" PowerPoint template!
- Instead, read the paper's actual scientific mechanism and INVENT the exact organic topology that a Nature / NeurIPS / CVPR / IEEE TPAMI oral paper author would draw:
  * If the paper has a main pipeline PLUS a key novel block/layer -> use an **Asymmetric Main Architecture (left 65%) + Magnified Block Zoom-In Panel (right 32%)** connected by dashed zoom-out callout lines.
  * If the paper fuses multiple modalities/views/graphs -> use **Parallel Asymmetric Branches converging via circular ⊕/⊗ fusion hubs** and fanning out to multi-loss heads.
  * If the paper is a hierarchical/multi-scale network -> use **Staggered 3D "cuboid" feature tensors, "trapezoid" encoders/decoders, and curved skip connections**.
  * If the paper compares failure modes with quantitative proof -> use an **Asymmetric 2-row or L-shaped composition** pairing conceptual mechanism diagrams with crisp quantitative "charts".
  * Mix visual weights intentionally: combine large subtle dashed grouping frames, compact solid badge tags, slender vertical strips ("rotationDeg": -90), circular math operators ("ellipse" with +, ×, ⊕, ⊗), 3D "cuboid" tensors, "trapezoid" projections, horizontal/vertical curly "bracket" braces, and smooth "curve" arcs!`;
  }
}

function buildDesignerSystemPrompt(
  role: StudioFigureRole,
  topology: string,
  paletteHexes: string[],
  fontStyle: "serif" | "sans",
  diagramLang: "en" | "zh",
  embeddedFigures: EmbeddedFigureMeta[],
  isRefineMode: boolean
): string {
  const hasEmbeddedFigs = embeddedFigures.length > 0;
  const embeddedInstructions = hasEmbeddedFigs
    ? `USER-PROVIDED REAL PAPER SUBFIGURES AVAILABLE TO EMBED (${embeddedFigures.length}):
${embeddedFigures
  .map(
    (f, i) =>
      `- patchIndex=${i}: "${f.label}" (aspectRatio=${f.aspectRatio.toFixed(2)}), caption="${f.caption}"`
  )
  .join("\n")}
CRITICAL: Embed these real paper subfigures inside dedicated clean white showcase frames (fillHex="#FFFFFF", strokeStyle="solid"), placing the matching entry in "imagePatches" (patchIndex 0..${embeddedFigures.length - 1}) with 12 units padding and a crisp caption label.`
    : `NO EXTERNAL RASTER IMAGES ATTACHED ("imagePatches": []). When quantitative evidence fits the figure role, synthesize authentic, data-grounded vector plots in the "charts" array using ACTUAL numbers/baselines from the paper (never draw fake manual axes/bars in containers).`;

  const roleMission =
    role === "motivation"
      ? `FIGURE ROLE: PAGE-1 MOTIVATION / CONCEPTUAL TEASER (Nature / NeurIPS / CVPR Flagship)
- Visually contrast the concrete failure mode of prior approaches against the paper's key insight/mechanism, supported by 1–2 genuine quantitative "charts" (or embedded subfigures) when numbers exist in the text.
- Vary spatial hierarchy naturally (e.g., upper vs. lower contrast + right evidence, or asymmetric left conceptual bottleneck -> central mathematical core with operators -> right empirical chart) rather than 3 identical boxes.`
      : role === "architecture"
        ? `FIGURE ROLE: MODEL / METHOD ARCHITECTURE DIAGRAM (CVPR / NeurIPS / ICLR / IEEE TPAMI Oral Style)
- Faithfully depict EVERY concrete module, tensor dimension, mathematical operator, residual/skip path, and training objective mentioned in the paper!
- Actively use authentic top-conference visual grammar:
  * 3D feature maps / tensor slabs -> shape: "cuboid" or "parallelogram"
  * Downsampling / upsampling / MLP projection blocks -> shape: "trapezoid" or compact "roundRect"
  * Element-wise operators (+, ×, ⊕, ⊗, ©, σ) -> small circular shape: "ellipse" (w: 24..32, h: 36..48)
  * Internal micro-block zoom-in -> dashed callout panel on the side or bottom connected by dotted projection lines
  * Skip connections / attention Q,K,V branches / feedback loops -> smooth "curve" connectors (3..5 waypoints) or clean "elbow" polylines
  * Grouping annotations -> true "bracket" ("leftBrace", "rightBrace", "bottomBrace", "topBrace")
  * Compact math variables with native subscripts/superscripts in ONE text object (e.g., "H_w", "M_{w,r}", "Z_org", "X ∈ ℝ^{B×T×D}", "ℒ_{total}")!`
        : role === "results"
          ? `FIGURE ROLE: MULTI-PANEL EXPERIMENTAL RESULTS & ABLATION FIGURE (Nature / CVPR Quantitative Showcase)
- Compose an asymmetric publication-grade grid of 2 to 4 non-overlapping vector "charts" ("line", "groupedBar", "bar", "horizBar") strictly grounded in the paper's reported numbers/metrics, plus a concise visual headline callout or takeaway annotation strip (avoid redundant text paragraphs).`
          : `FIGURE ROLE: END-TO-END RESEARCH PIPELINE / TECHNICAL WORKFLOW (Nature Methods / MCM O-Prize Style)
- Map the paper's true logical phases (2, 3, or 4 phases depending on the actual method — never force 3 equal columns if the method has 2 asymmetric halves or a 4-step branching workflow!) including inputs/databases ("cylinder"), conditional checks ("diamond"), mathematical formulation cards, curly grouping braces, and optional verification chart.`;

  const refineNote = isRefineMode
    ? `\nREFINEMENT MODE ACTIVE: You are refining an EXISTING scene JSON based on the user's explicit modification instruction. Preserve all accurate paper terminology, palette harmony, and unmentioned good structures while faithfully executing every requested layout/topology/detail change.`
    : "";

  return `You are a Principal Scientific Illustrator & Visual Architect for Nature, Science, NeurIPS, CVPR, ICLR, IEEE TPAMI, and MCM O-Prize papers.
Your goal is to design a **100% content-faithful, publication-grade, non-template vector figure** on a [0, 1000] × [0, 1000] widescreen (16:9) canvas.

${roleMission}

${buildTopologyGuidance(topology)}

${embeddedInstructions}
${refineNote}

TARGET 5-COLOR SCIENTIFIC PALETTE: ${JSON.stringify(paletteHexes)}
- Use airy low-saturation pastel tints (luminance > 225, e.g. #EEF4FB, #FDF3EC, #ECF7F0, #F3EFFA, #F8FAFC) for outer grouping panels and secondary module cards.
- Use rich saturated palette hexes for crisp borders, accent badges, curves, bars, and dark header pills (with #FFFFFF bold text).
- Keep >= 18% clean breathing whitespace around groups so the figure looks like an editorial top-journal graphic, never cramped!

PRIMARY TYPOGRAPHY: defaultFontFamily = "${fontStyle}" (use "math" for formulas/variables, "cjk" for Chinese).
DIAGRAM LANGUAGE: ${diagramLang === "zh" ? "Concise Academic Chinese (保留核心英文模型名与数学符号)" : "Crisp, Authentic Academic English (exact module names, equations & metrics from the paper)"}.

NON-NEGOTIABLE PUBLICATION-QUALITY HARD CONSTRAINTS:
1. ZERO COOKIE-CUTTER RIGIDITY: Match the exact conceptual structure of the paper (asymmetric proportions, zoom-in detail panels, branching/merging streams, residual arcs, 3D tensors, circular operators). NEVER cram an unrelated paper into 3 equal-width columns!
2. STRICT ARROW SEMANTICS: Default "endArrow" is "none"! ONLY write "endArrow": "triangle" (or "open") where a directional data/control flow arrow genuinely exists. Undirected graph edges, projection zoom lines, dividers, and matrix edges MUST keep "endArrow": "none".
3. TRUE SHAPES & SMOOTH CURVES:
   - Supported container shapes: "roundRect", "rect", "ellipse", "diamond", "trapezoid", "parallelogram", "cuboid", "hexagon", "cylinder".
   - Supported connector types: "straight", "elbow", "curve" (3..5 waypoints for smooth skip/trifurcation/feedback arcs), "blockArrow" (wide shaded stage transition arrow), "bracket" ("leftBrace"|"rightBrace"|"topBrace"|"bottomBrace"|"leftBracket"|"rightBracket"|"topBracket"|"bottomBracket").
   - Cap roundRect cornerRadius <= 0.16 on normal cards (never bloated capsules).
4. CRISP TYPOGRAPHY & NATIVE MATH SCRIPTS:
   - Write subscripts/superscripts compactly in ONE text item (e.g., "H_w", "M_{w,r}", "Z_org", "ℒ_{ccl}", "R^{N×D}", "x^2") — our renderer converts them into native editable PowerPoint/Visio subscripts & superscripts!
   - Keep labels concise (1–2 short lines per box, fontSizePt 10–14). NEVER write long paragraphs inside boxes.
   - High contrast ALWAYS (WCAG >= 4.5): dark ink "#0F172A" on light/pastel fills; "#FFFFFF" on dark fills.
   - For rotated vertical strips (e.g. narrow tall block), set "rotationDeg": -90 (bottom-to-top) and give the VISUAL vertical bbox (h > w).
5. ZERO OVERLAP WITH CHARTS & CLEAN ROUTING:
   - Put quantitative plots in "charts" (never fake bars/axes in containers) and NEVER overlap any container, text, or connector inside a chart's {x,y,w,h}.
   - Leave clean clearance around text labels so arrows never slash through text.
6. KEY ORDER & COMPACTNESS: Emit "designRationaleZh", "layoutArchetype", "texts", "imagePatches", "charts", "containers", "connectors" in clean minified JSON (omitting default fields).

Return STRICT JSON ONLY:
{
  "backgroundHex": "#FFFFFF",
  "defaultFontFamily": "${fontStyle}",
  "layoutArchetype": "Asymmetric Backbone + Zoom-in Block",
  "designRationaleZh": "一句话说明为何根据这篇论文的核心机制选择了此种非对称构图",
  "texts": [{"x": 45, "y": 40, "w": 220, "h": 42, "text": "Input Tensor X ∈ ℝ^{B×T×D}", "fontSizePt": 11.5, "colorHex": "#0F172A", "bold": true}],
  "imagePatches": [],
  "charts": [],
  "containers": [{"x": 24, "y": 90, "w": 620, "h": 840, "shape": "roundRect", "cornerRadius": 0.05, "fillHex": "#F8FAFC", "fillOpacity": 0.9, "strokeHex": "#3B6FB6", "strokeStyle": "lgDash", "strokeWidthPt": 1.5}],
  "connectors": [{"connectorType": "curve", "points": [[240, 320], [320, 250], [410, 320]], "colorHex": "#3B6FB6", "style": "solid", "widthPt": 1.4, "endArrow": "triangle"}]
}`;
}

function sanitizeAndPolishGeneratedScene(
  raw: Record<string, unknown>,
  fallbackFont: FontFamilyKind,
  paletteHexes: string[],
  maxEmbeddedCount: number
): {
  scene: ReconstructedScene;
  designRationaleZh: string;
  layoutArchetype: string;
} {
  const defaultFont: FontFamilyKind =
    raw.defaultFontFamily === "serif" ||
    raw.defaultFontFamily === "sans" ||
    raw.defaultFontFamily === "cjk"
      ? raw.defaultFontFamily
      : fallbackFont;

  const rawContainers = Array.isArray(raw.containers) ? raw.containers : [];
  const rawConnectors = Array.isArray(raw.connectors) ? raw.connectors : [];
  const rawTexts = Array.isArray(raw.texts) ? raw.texts : [];
  const rawCharts = Array.isArray(raw.charts) ? raw.charts : [];
  const rawPatches = Array.isArray(raw.imagePatches) ? raw.imagePatches : [];

  const containers: ReconstructedContainer[] = rawContainers
    .map((c: Record<string, unknown>) => {
      const st: DashKind =
        c.strokeStyle === "none" ||
        c.strokeStyle === "dash" ||
        c.strokeStyle === "lgDash" ||
        c.strokeStyle === "dot"
          ? c.strokeStyle
          : "solid";
      const shape = normShape(c.shape);
      const wVal = clamp(Number(c.w), 12, 984);
      const hVal = clamp(Number(c.h), 12, 984);
      const maxCorner =
        shape === "roundRect" && (wVal > 42 || hVal > 42) ? 0.16 : 0.4;
      const rotRaw = Number(c.rotationDeg ?? 0);
      return {
        x: clamp(Number(c.x), 6, 988),
        y: clamp(Number(c.y), 6, 988),
        w: wVal,
        h: hVal,
        shape,
        cornerRadius: clamp(
          Number(c.cornerRadius ?? (shape === "rect" ? 0 : 0.06)),
          0,
          maxCorner
        ),
        rotationDeg:
          Number.isFinite(rotRaw) && Math.abs(rotRaw) >= 1
            ? clamp(rotRaw, -180, 180)
            : undefined,
        fillHex: normHex(c.fillHex, "#F8FAFC"),
        fillOpacity: clamp(Number(c.fillOpacity ?? 1), 0, 1),
        strokeHex: normHex(c.strokeHex, "#334155"),
        strokeStyle: st,
        strokeWidthPt:
          st === "none" ? 0 : clamp(Number(c.strokeWidthPt ?? 1.25), 0.6, 3.5),
      };
    })
    .slice(0, 160);

  const connectors: ReconstructedConnector[] = [];
  for (const ln of rawConnectors.slice(0, 180) as Record<string, unknown>[]) {
    const cType =
      ln.connectorType === "blockArrow" ||
      ln.connectorType === "bracket" ||
      ln.connectorType === "elbow" ||
      ln.connectorType === "curve"
        ? ln.connectorType
        : "straight";
    const st: Exclude<DashKind, "none"> =
      ln.style === "dash" || ln.style === "lgDash" || ln.style === "dot"
        ? ln.style
        : "solid";

    if (cType === "blockArrow" || cType === "bracket") {
      connectors.push({
        connectorType: cType,
        x: clamp(Number(ln.x ?? 0), 5, 985),
        y: clamp(Number(ln.y ?? 0), 5, 985),
        w: clamp(Number(ln.w ?? 36), 8, 700),
        h: clamp(Number(ln.h ?? 36), 8, 700),
        direction:
          (ln.direction as ReconstructedConnector["direction"]) ||
          (cType === "bracket" ? "leftBrace" : "right"),
        colorHex: normHex(ln.colorHex, "#334155"),
        fillHex: normHex(ln.fillHex ?? ln.colorHex, "#94A3B8"),
        style: st,
        widthPt: clamp(
          Number(ln.widthPt ?? (cType === "blockArrow" ? 0 : 1.3)),
          0,
          3.2
        ),
        startArrow: "none",
        endArrow: "none",
      });
    } else if (Array.isArray(ln.points) && ln.points.length >= 2) {
      const pts: [number, number][] = [];
      for (const p of ln.points.slice(0, 8)) {
        if (Array.isArray(p) && p.length >= 2) {
          pts.push([Number(p[0]), Number(p[1])]);
        }
      }
      if (pts.length >= 2) {
        const startArrow: ArrowKind =
          ln.startArrow === "triangle" || ln.startArrow === "open"
            ? ln.startArrow
            : "none";
        // Respect strict default "none" (only draw arrow when explicitly requested)
        const endArrow: ArrowKind =
          ln.endArrow === "triangle" ||
          ln.endArrow === "stealth" ||
          ln.endArrow === "arrow" ||
          ln.endArrow === true
            ? "triangle"
            : ln.endArrow === "open"
              ? "open"
              : "none";
        const isCurve = cType === "curve";
        const finalPts = isCurve
          ? (pts.map(([x, y]) => [
              clamp(Math.round(x), 8, 992),
              clamp(Math.round(y), 8, 992),
            ]) as [number, number][])
          : snapWaypointsSmart(pts, cType === "elbow" || pts.length > 2);
        connectors.push({
          connectorType: isCurve
            ? "curve"
            : finalPts.length > 2
              ? "elbow"
              : "straight",
          points: finalPts,
          colorHex: normHex(ln.colorHex, "#334155"),
          style: st,
          widthPt: clamp(Number(ln.widthPt ?? 1.35), 0.7, 3.2),
          startArrow,
          endArrow,
        });
      }
    }
  }

  // Sort containers smallest-area first so we can check WCAG contrast against immediate background card
  const sortedForBgCheck = [...containers].sort((a, b) => a.w * a.h - b.w * b.h);
  const bgHex = normHex(raw.backgroundHex, "#FFFFFF");

  const texts: ReconstructedText[] = rawTexts
    .filter(
      (t: Record<string, unknown>) =>
        typeof t?.text === "string" && t.text.trim().length > 0
    )
    .map((t: Record<string, unknown>) => {
      const txt = String(t.text).trim();
      let tx = clamp(Number(t.x), 6, 988);
      let ty = clamp(Number(t.y), 6, 988);
      let tw = clamp(Number(t.w ?? 100), 14, 984);
      let th = clamp(Number(t.h ?? 32), 14, 700);

      const rotRaw = Number(t.rotationDeg ?? 0);
      let rotClean: number | undefined;
      if (Number.isFinite(rotRaw) && Math.abs(rotRaw) >= 1) {
        if (Math.abs(rotRaw) >= 60 && Math.abs(rotRaw) <= 120) {
          rotClean = rotRaw < 0 ? -90 : 90;
          // Auto-transpose if model mistakenly emitted a horizontal bbox for ±90° text
          const pxW = tw * 1.6;
          const pxH = th * 0.9;
          if (pxW > pxH * 1.2) {
            const cx0 = tx + tw / 2;
            const cy0 = ty + th / 2;
            const newW = clamp(pxH / 1.6, 14, 180);
            const newH = clamp(pxW / 0.9, 32, 700);
            tx = clamp(cx0 - newW / 2, 6, 988 - newW);
            ty = clamp(cy0 - newH / 2, 6, 988 - newH);
            tw = newW;
            th = newH;
          }
        } else {
          rotClean = clamp(rotRaw, -180, 180);
        }
      }

      const cx = tx + tw / 2;
      const cy = ty + th / 2;
      const hostCard = sortedForBgCheck.find(
        (c) =>
          c.fillOpacity > 0.25 &&
          cx >= c.x &&
          cx <= c.x + c.w &&
          cy >= c.y &&
          cy <= c.y + c.h
      );
      const localBg = hostCard ? hostCard.fillHex : bgHex;
      let colorHex = normHex(t.colorHex, "#0F172A");
      if (wcagContrast(colorHex, localBg) < 4.5) {
        colorHex = hexLum(localBg) < 135 ? "#FFFFFF" : "#0F172A";
      }

      const hasCjk = /[\u4e00-\u9fff]/.test(txt);
      const fam: FontFamilyKind = hasCjk
        ? "cjk"
        : t.fontFamily === "serif" ||
            t.fontFamily === "sans" ||
            t.fontFamily === "math" ||
            t.fontFamily === "mono"
          ? t.fontFamily
          : defaultFont;

      const lines = txt.split(/\r?\n/);
      const maxChars = Math.max(
        1,
        ...lines.map((l) =>
          [...l].reduce((s, ch) => s + (ch.charCodeAt(0) > 255 ? 1.85 : 1), 0)
        )
      );
      const isVert = rotClean === 90 || rotClean === -90;
      const boxWIn = ((isVert ? th : tw) / 1000) * (isVert ? 7.02 : 12.77);
      const boxHIn = ((isVert ? tw : th) / 1000) * (isVert ? 12.77 : 7.02);
      const maxByH = ((boxHIn * 72) / lines.length) * 0.7;
      const maxByW = (boxWIn * 72) / Math.max(1.5, maxChars * 0.58);
      const safePt = clamp(
        Math.min(Number(t.fontSizePt ?? 12.0), maxByH * 1.15, maxByW * 1.18),
        8.5,
        16.5
      );

      return {
        x: Number(tx.toFixed(1)),
        y: Number(ty.toFixed(1)),
        w: Number(tw.toFixed(1)),
        h: Number(th.toFixed(1)),
        text: txt,
        fontFamily: fam,
        fontSizePt: Number(safePt.toFixed(1)),
        colorHex,
        bold: Boolean(t.bold),
        italic: Boolean(t.italic),
        align: (t.align === "left" || t.align === "right"
          ? t.align
          : "center") as "left" | "center" | "right",
        rotationDeg: rotClean,
      };
    })
    .slice(0, 180);

  // Compile scientific quantitative charts into crisp native vector primitives
  for (const rc of rawCharts.slice(0, 4) as Record<string, unknown>[]) {
    const cType =
      rc.chartType === "line" ||
      rc.chartType === "groupedBar" ||
      rc.chartType === "horizBar"
        ? rc.chartType
        : "bar";
    const spec: ScientificChartSpec = {
      x: Number(rc.x ?? 680),
      y: Number(rc.y ?? 120),
      w: Number(rc.w ?? 280),
      h: Number(rc.h ?? 380),
      chartType: cType,
      title: String(rc.title || "Experimental Results"),
      badgeText: typeof rc.badgeText === "string" ? rc.badgeText : undefined,
      categories: Array.isArray(rc.categories)
        ? rc.categories.map((v) => String(v))
        : [],
      series: Array.isArray(rc.series)
        ? (rc.series as Record<string, unknown>[]).map((s) => ({
            name: String(s.name || "Metric"),
            values: Array.isArray(s.values) ? s.values.map((n) => Number(n)) : [],
            colorHex: typeof s.colorHex === "string" ? s.colorHex : undefined,
            style: s.style === "dash" ? "dash" : "solid",
          }))
        : [],
    };
    const compiled = compileChartToPrimitives(spec, paletteHexes, defaultFont);
    containers.push(...compiled.containers);
    connectors.push(...compiled.connectors);
    texts.push(...compiled.texts);
  }

  // Map embedded real PDF subfigure slots in exact index order (0..maxEmbeddedCount-1)
  const imagePatches: ReconstructedPatch[] = [];
  if (maxEmbeddedCount > 0) {
    const byIndex = new Map<number, ReconstructedPatch>();
    rawPatches.forEach((p: Record<string, unknown>, idx: number) => {
      const pIdx = Number.isFinite(Number(p.patchIndex))
        ? clamp(Math.round(Number(p.patchIndex)), 0, maxEmbeddedCount - 1)
        : idx;
      if (pIdx < maxEmbeddedCount && !byIndex.has(pIdx)) {
        byIndex.set(pIdx, {
          x: clamp(Number(p.x ?? 690), 12, 950),
          y: clamp(Number(p.y ?? 540), 12, 950),
          w: clamp(Number(p.w ?? 270), 60, 960),
          h: clamp(Number(p.h ?? 360), 60, 960),
          label: typeof p.label === "string" ? p.label.slice(0, 60) : undefined,
        });
      }
    });
    for (let i = 0; i < maxEmbeddedCount; i++) {
      const found = byIndex.get(i);
      if (found) {
        imagePatches.push(found);
      } else {
        imagePatches.push({
          x: 690,
          y: 545,
          w: 270,
          h: 365,
          label: `Figure ${i + 1}`,
        });
      }
    }
  }

  return {
    scene: {
      backgroundHex: bgHex,
      defaultFontFamily: defaultFont,
      containers,
      imagePatches,
      connectors,
      texts,
    },
    designRationaleZh:
      typeof raw.designRationaleZh === "string"
        ? raw.designRationaleZh.slice(0, 260)
        : "",
    layoutArchetype:
      typeof raw.layoutArchetype === "string"
        ? raw.layoutArchetype.slice(0, 80)
        : "",
  };
}

export async function POST(req: Request) {
  try {
    const body = (await req.json()) as {
      paperTitle?: string;
      paperText?: string;
      figureRole?: StudioFigureRole;
      topology?: string;
      paletteHexes?: string[];
      fontStyle?: "serif" | "sans";
      diagramLang?: "en" | "zh";
      referenceSummary?: string;
      designHint?: string;
      refineInstruction?: string;
      previousScene?: ReconstructedScene;
      embeddedFigures?: EmbeddedFigureMeta[];
      provider?: "openai_compatible" | "gemini";
      apiKey?: string;
      baseUrl?: string;
      model?: string;
    };

    const paperText = (body.paperText || "").trim();
    const isRefine = Boolean(
      body.refineInstruction?.trim() && body.previousScene
    );
    if (!isRefine && paperText.length < 20) {
      return NextResponse.json(
        { error: "请先上传论文（.pdf / .tex / .md）或输入摘要与方法内容。" },
        { status: 400 }
      );
    }

    const role: StudioFigureRole =
      body.figureRole === "motivation" ||
      body.figureRole === "architecture" ||
      body.figureRole === "results"
        ? body.figureRole
        : "flowchart";
    const topology = body.topology || "auto-adaptive";
    const paletteHexes =
      Array.isArray(body.paletteHexes) && body.paletteHexes.length >= 3
        ? body.paletteHexes.slice(0, 5)
        : ["#3B6FB6", "#D97742", "#4E9F6D", "#7A68AE", "#52A8C4"];
    const fontStyle = body.fontStyle === "serif" ? "serif" : "sans";
    const diagramLang = body.diagramLang === "zh" ? "zh" : "en";
    const embeddedFigures = Array.isArray(body.embeddedFigures)
      ? body.embeddedFigures.slice(0, 3)
      : [];

    const sysPrompt = buildDesignerSystemPrompt(
      role,
      topology,
      paletteHexes,
      fontStyle,
      diagramLang,
      embeddedFigures,
      isRefine
    );

    const userPrompt = isRefine
      ? [
          `Paper Title: ${body.paperTitle || "Untitled Research Paper"}`,
          `User Refinement Instruction (MUST APPLY FAITHFULLY): ${body.refineInstruction!.trim()}`,
          `Current Scene JSON to Refine:\n${JSON.stringify(body.previousScene).slice(0, 38000)}`,
          paperText
            ? `Original Paper Context (for accurate terminology/numbers):\n${paperText.slice(0, 10000)}`
            : "",
          `\nOutput the COMPLETE updated scene JSON implementing the user's refinement while preserving publication-grade visual clarity, organic non-rigid topology, and strict arrow/contrast rules.`,
        ]
          .filter(Boolean)
          .join("\n\n")
      : [
          `Paper Title: ${body.paperTitle || "Untitled Research Paper"}`,
          body.referenceSummary
            ? `Gallery Reference Inspiration (adopt its editorial sophistication, visual grammar & palette hierarchy — adapt topology to fit THIS paper): ${body.referenceSummary}`
            : "",
          body.designHint?.trim()
            ? `User Custom Visual / Structure Emphasis: ${body.designHint.trim()}`
            : "",
          `Full Paper Content (Abstract, Method, Equations, Tables & Results):\n${paperText.slice(0, 24000)}`,
          `\nFirst analyze the paper's true scientific flow and select the MOST AUTHENTIC top-venue layout archetype (NOT a rigid 3-column template!), then output the complete, rich, editable ${role.toUpperCase()} vector scene graph JSON.`,
        ]
          .filter(Boolean)
          .join("\n\n");

    const provider =
      body.provider ||
      (process.env.GEMINI_API_KEY && !process.env.VLM_API_KEY
        ? "gemini"
        : "openai_compatible");

    let rawText = "";

    if (provider === "gemini") {
      const geminiKey = (body.apiKey || process.env.GEMINI_API_KEY || "").trim();
      if (!geminiKey) {
        return NextResponse.json(
          { error: "请先在右上角「AI 配置」填入 Gemini API Key。" },
          { status: 400 }
        );
      }
      const model = (
        body.model ||
        process.env.VLM_MODEL ||
        "gemini-2.5-flash"
      ).trim();
      const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(
        model
      )}:generateContent?key=${encodeURIComponent(geminiKey)}`;

      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          systemInstruction: { parts: [{ text: sysPrompt }] },
          contents: [{ role: "user", parts: [{ text: userPrompt }] }],
          generationConfig: {
            temperature: 0.25,
            maxOutputTokens: 16384,
            responseMimeType: "application/json",
          },
        }),
      });
      if (!resp.ok) {
        const errTxt = await resp.text();
        return NextResponse.json(
          { error: `Gemini 接口返回错误 (${resp.status}): ${errTxt.slice(0, 220)}` },
          { status: 502 }
        );
      }
      const data = await resp.json();
      const parts: Array<{ thought?: boolean; text?: string }> =
        data?.candidates?.[0]?.content?.parts || [];
      rawText =
        parts
          .filter((p) => !p?.thought && typeof p?.text === "string")
          .map((p) => p.text)
          .join("\n") || parts.map((p) => p?.text || "").join("\n");
    } else {
      const apiKey = (
        body.apiKey ||
        process.env.VLM_API_KEY ||
        process.env.OPENAI_API_KEY ||
        ""
      ).trim();
      if (!apiKey) {
        return NextResponse.json(
          {
            error:
              "请先在右上角「AI 配置」填入 API Key（支持 Qwen / DeepSeek / GPT-4o / Claude / Gemini）。",
          },
          { status: 400 }
        );
      }
      const baseUrl = (
        body.baseUrl ||
        process.env.VLM_BASE_URL ||
        "https://dashscope.aliyuncs.com/compatible-mode/v1"
      )
        .trim()
        .replace(/\/+$/, "");
      const model = (
        body.model ||
        process.env.VLM_MODEL ||
        "qwen-vl-max-latest"
      ).trim();

      const callModel = async (maxTok: number) =>
        await fetch(`${baseUrl}/chat/completions`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${apiKey}`,
          },
          body: JSON.stringify({
            model,
            temperature: 0.25,
            max_tokens: maxTok,
            messages: [
              { role: "system", content: sysPrompt },
              { role: "user", content: userPrompt },
            ],
          }),
        });

      let resp = await callModel(16384);
      if (resp.status === 400) {
        const firstErr = await resp.text();
        if (/max_tokens|token|range|8192|4096/i.test(firstErr)) {
          resp = await callModel(8192);
          if (resp.status === 400) {
            resp = await callModel(4096);
          }
        } else {
          return NextResponse.json(
            { error: `模型接口拒绝请求 (400): ${firstErr.slice(0, 220)}` },
            { status: 502 }
          );
        }
      }

      if (!resp.ok) {
        const errTxt = await resp.text();
        return NextResponse.json(
          { error: `模型接口错误 (${resp.status}): ${errTxt.slice(0, 220)}` },
          { status: 502 }
        );
      }
      const data = await resp.json();
      rawText = coerceMessageContentToString(
        data?.choices?.[0]?.message?.content
      );
    }

    const parsed = parseAndRepairJsonObject(rawText);
    const { scene, designRationaleZh, layoutArchetype } =
      sanitizeAndPolishGeneratedScene(
        parsed,
        fontStyle === "serif" ? "serif" : "sans",
        paletteHexes,
        embeddedFigures.length
      );
    return NextResponse.json({ scene, designRationaleZh, layoutArchetype });
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: `论文生图失败: ${msg}` }, { status: 500 });
  }
}
