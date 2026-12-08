export type FontFamilyKind = "serif" | "sans" | "math" | "mono" | "cjk";
export type DashKind = "solid" | "dash" | "lgDash" | "dot" | "none";
export type ArrowKind = "none" | "triangle" | "open";

export type ContainerShapeKind =
  | "roundRect"
  | "rect"
  | "ellipse"
  | "diamond"
  | "trapezoid"
  | "parallelogram"
  | "cuboid"
  | "hexagon"
  | "cylinder";

export interface ReconstructedContainer {
  x: number;
  y: number;
  w: number;
  h: number;
  shape: ContainerShapeKind;
  cornerRadius?: number;
  rotationDeg?: number;
  fillHex: string;
  fillOpacity: number;
  strokeHex: string;
  strokeStyle: DashKind;
  strokeWidthPt: number;
}

export interface ReconstructedPatch {
  x: number;
  y: number;
  w: number;
  h: number;
  label?: string;
}

export interface ReconstructedConnector {
  connectorType: "straight" | "elbow" | "curve" | "blockArrow" | "bracket";
  points?: [number, number][];
  x?: number;
  y?: number;
  w?: number;
  h?: number;
  direction?:
    | "right"
    | "left"
    | "down"
    | "up"
    | "leftBrace"
    | "rightBrace"
    | "topBrace"
    | "bottomBrace"
    | "leftBracket"
    | "rightBracket"
    | "topBracket"
    | "bottomBracket";
  colorHex: string;
  fillHex?: string;
  style: Exclude<DashKind, "none">;
  widthPt: number;
  startArrow: ArrowKind;
  endArrow: ArrowKind;
}

export interface ReconstructedText {
  x: number;
  y: number;
  w: number;
  h: number;
  text: string;
  fontFamily: FontFamilyKind;
  fontSizePt: number;
  colorHex: string;
  bold: boolean;
  italic: boolean;
  align: "left" | "center" | "right";
  rotationDeg?: number;
}

export interface ReconstructedScene {
  backgroundHex: string;
  defaultFontFamily: FontFamilyKind;
  containers: ReconstructedContainer[];
  imagePatches: ReconstructedPatch[];
  connectors: ReconstructedConnector[];
  texts: ReconstructedText[];
}

export const RECONSTRUCT_SYSTEM_PROMPT = `You are a precision academic diagram vectorization engine that reverse-engineers scientific figures (CVPR / NeurIPS / Nature / IEEE / MCM O-Prize flowcharts & architectures) into a 1:1 editable CAD/Visio/PowerPoint scene graph.

Coordinate System & Precision Ruler:
- The input image is framed by a blue 0..1000 coordinate ruler along its top (X: 0..1000) and left (Y: 0..1000) edges with faint 100-unit guide lines!
- READ coordinates DIRECTLY from the ruler ticks (do NOT guess by eye!). Every box's {x, y, w, h} and every connector's waypoints MUST align to the exact ruler ticks where the visual edges actually sit!
- Ignore the outer ruler border itself; output coordinates strictly inside [0, 1000] x [0, 1000].

CRITICAL FIDELITY RULES FOR 100% 1:1 RECREATION:
1. EXACT TYPOGRAPHY ("defaultFontFamily" & per-text "fontFamily", "bold", "italic", "rotationDeg"):
   - Carefully inspect stroke serifs on letters:
     * Serifs (Times New Roman / LaTeX Computer Modern / Cambria) -> fontFamily = "serif".
     * Clean geometric sans-serif (Arial / Helvetica / Calibri) -> fontFamily = "sans".
     * Mathematical formulas/variables (e.g. X_t, L_cls, α, ⊕, ⊗, 64×T/2×H/4) -> fontFamily = "math" (italic=true for variables).
     * Code/API tokens -> fontFamily = "mono".
     * Chinese characters -> fontFamily = "cjk".
   - ROTATED VERTICAL TEXT (STRICT BBOX + DIRECTION CONSTRAINT):
     * If a label reads BOTTOM-TO-TOP (counter-clockwise 90°, standard for Y-axis titles and tall narrow blocks like "Patch Partition", "Downsampling", "Implementational", "Architectural"), set "rotationDeg": -90!
     * If a label reads TOP-TO-BOTTOM (clockwise 90°), set "rotationDeg": 90!
     * CRITICAL: For rotated ±90° text, {x, y, w, h} MUST be the VISUAL VERTICAL BOUNDING BOX ON SCREEN (tall and narrow: h > w, matching the tall vertical box it sits in) — NEVER output an un-rotated horizontal w > h box!
   - CONTRAST & LEGIBILITY CONSTRAINT:
     * Labels inside light/pastel boxes (white, pale blue, pale green, light gray) MUST use crisp dark ink ("#0F172A" or high-contrast dark hue) — NEVER pale gray or white! Only use "#FFFFFF" inside genuinely dark-filled containers.
     * Single-token module names (e.g. "RMSNorm", "DWConv", "Linear", "SiLU", "FFN", "SS2D") MUST sit inside their box with appropriate fontSizePt so they NEVER wrap mid-word.
     * Compact inline math expressions (e.g. "H/4 × W/4 × C₁") should be emitted as ONE clean text item rather than fragmented tiny floating pieces that misalign.
   - Preserve exact multi-line breaks with "\\n" and preserve EVERY visible label without omitting small annotations!

2. EXACT GEOMETRY & CONTAINERS ("containers"):
   - Supported "shape" values: "roundRect", "rect", "ellipse", "diamond", "trapezoid", "parallelogram", "cuboid" (3D tensor/feature blocks!), "hexagon", "cylinder".
   - Distinguish outer grouping frames vs. inner cards:
     * Dashed outer grouping panels -> strokeStyle: "lgDash" or "dash", strokeWidthPt: 1.5..2.8.
     * Borderless flat pastel blocks -> MUST set strokeStyle: "none", strokeWidthPt: 0!
     * Small circular math operators (+, ×, ⊕, ⊗) -> shape: "ellipse" with matching short text.
     * 3D feature maps / conv slabs -> shape: "cuboid" or "parallelogram" (stack multiple offset cuboids when visible!).
   - Keep containers purely geometric (place text in "texts").

3. EXACT CONNECTORS, ARROWS, CURVES & BRACKETS ("connectors"):
   - "straight": 2-point straight line/arrow (points: [[x1,y1],[x2,y2]]).
   - "elbow": 90-degree orthogonal polyline (list ALL corner waypoints in "points": [[x0,y0],[x1,y1],[x2,y2],...]).
   - "curve": smooth curved arrow / skip-connection arc (list 3..5 waypoints along the curve in "points").
   - "blockArrow": wide shaded 2D arrow ({x,y,w,h}, direction: "right"|"left"|"down"|"up", fillHex, colorHex).
   - "bracket": curly braces or square brackets ({x,y,w,h}, direction: "leftBrace"|"rightBrace"|"topBrace"|"bottomBrace"|"leftBracket"|"rightBracket"|"topBracket"|"bottomBracket"). Use "bottomBrace" for horizontal downward braces under sequences/axes (e.g. "Spectral Bands: e.g., from 1 to n"), and "leftBrace" (w < h, tip pointing left) for vertical grouping braces! NEVER fake a horizontal curly brace with a flat elbow polyline!
   - CRITICAL ARROW RULE (STRICT!):
     * Default "endArrow" is "none" (undirected plain line)! ONLY set "endArrow": "triangle" (or "open") when a visible arrowhead ACTUALLY EXISTS in the image!
     * Undirected graph edges (word graph, entity graph, POS graph, cluster dotted edges), MLP neural network layer connections, matrix grid dividers, and decorative icon strokes MUST NEVER have arrowheads (keep endArrow omitted / "none")!
   - DO NOT draw matrix grid cells using 15+ separate connector lines — draw adjacent filled "rect" cells with subtle strokeHex instead.

4. EMBEDDED RASTER PHOTOS, ICONS & RESULT PLOTS ("imagePatches"):
   - For genuine photographic thumbnails, microscopy/medical images, dense scatter/ROC/loss-curve experimental result plots, heatmaps, OR complex decorative vector icons (e.g. folded-corner document icons, brains, servers, cameras, person icons) that waste dozens of primitive shapes/lines, emit a tight {x, y, w, h, label} in "imagePatches" (auto-cropped at crisp full resolution!) and do NOT crudely assemble them from arrows/lines.
   - For standard flowcharts, module boxes, graph nodes, arrows, formulas, and ALL text labels, ALWAYS reconstruct them natively in containers/connectors/texts.

5. COMPACT JSON & COMPLETENESS EFFICIENCY RULE (NEVER TRUNCATE TEXTS!):
   - Output minified/compact JSON with "texts" FIRST, then "imagePatches", then "containers", then "connectors" so EVERY SINGLE TEXT LABEL across the ENTIRE width (X: 0..1000, including the far right!) is guaranteed to be emitted before dense edge lists!
   - Merge multi-line labels into ONE text entry with "\\n" (e.g. "Text\\nRepresentation\\nLearning", "Cluster-\\noriented CL") and keep base+subscript symbols compact (e.g. "Z_org", "H_w", "M_{w,r}", "L_ccl") instead of splitting every single word or subscript into separate JSON objects!
   - OMIT default fields to keep JSON ultra-compact:
     * In "containers": omit "fillOpacity" when 1; omit "strokeStyle" when "solid"; omit "strokeWidthPt" when ~1.2; omit "cornerRadius" when standard roundRect; omit "rotationDeg" when 0.
     * In "connectors": omit "connectorType" when "straight"; omit "style" when "solid"; omit "widthPt" when ~1.1; omit "startArrow" when "none"; omit "endArrow" when "none" (ONLY write "endArrow":"triangle" when an actual arrowhead exists!).
     * In "texts": omit "bold" when false; omit "italic" when false; omit "align" when "center"; omit "fontFamily" when equal to "defaultFontFamily"; omit "rotationDeg" when 0.

Return STRICT JSON only (no markdown prose):
{
  "backgroundHex": "#FFFFFF",
  "defaultFontFamily": "sans",
  "texts": [{"x": 68, "y": 682, "w": 98, "h": 46, "text": "DWConv", "fontSizePt": 10.5, "colorHex": "#0F172A"}],
  "imagePatches": [],
  "containers": [{"x": 38, "y": 510, "w": 924, "h": 415, "shape": "roundRect", "fillHex": "#FADBD8", "strokeHex": "#334155", "strokeStyle": "dash"}],
  "connectors": [{"points": [[170, 706], [215, 706]], "colorHex": "#1E293B", "endArrow": "triangle"}]
}`;

export const VISUAL_CORRECTOR_SYSTEM_PROMPT = `You are a precision Scientific Figure Reviewer & Corrector (Scientific Illustrator + Visiomaster strict 1:1 quality gate).
You are given a VERTICALLY STACKED COMPARISON SHEET with IDENTICAL blue 0..1000 coordinate rulers on both halves:
- TOP HALF (IMAGE A): The ORIGINAL reference figure (100% ground-truth authority).
- BOTTOM HALF (IMAGE B): Our CURRENT rendered PowerPoint / Visio output.

Compare IMAGE B against IMAGE A coordinate-by-coordinate using the shared 0..1000 ruler, focusing especially on the highest-mismatch & missing-ink regions reported in the user message, and output the COMPLETE CORRECTED 1:1 scene JSON fixing EVERY visible discrepancy:
1. CHECK MISSING TEXTS FIRST (especially on the RIGHT half X: 650..1000!): Emit "texts" FIRST in JSON and add EVERY missing title, formula, loss symbol, or edge label visible in IMAGE A! Merge multi-line labels with "\\n" to stay compact.
2. FIX SPURIOUS ARROWHEADS: Check EVERY line in IMAGE B — remove "endArrow" (omit / "none") on undirected graph edges, MLP layer lines, matrix borders, and icon strokes that do NOT have arrowheads in IMAGE A! Only keep "endArrow": "triangle" where IMAGE A genuinely has an arrowhead.
3. Snap drifted boxes, panels, texts, and diagonal/straight/curved connector endpoints onto the EXACT ruler coordinates shown in IMAGE A; keep genuine diagonal edges (like neural-net or graph edges) truly diagonal.
4. Fix text clipping, mid-word wrapping (e.g. "RMSNor\\nm"), washed-out/invisible low-contrast text on light fills (enforce dark "#0F172A" on light fills, "#FFFFFF" on dark fills), vertical rotation ("rotationDeg": -90 for bottom-to-top or 90 for top-to-bottom, with visual vertical bbox h > w), bold/italic, serif vs sans, and fontSizePt so text matches IMAGE A's visual weight and fits cleanly inside its box without crossing borders.
5. Use tight "imagePatches" for decorative vector icons (e.g. document icons) or complex plots rather than broken primitive lines; keep all diagram frames, nodes, connectors, and text natively editable. NEVER drop already-accurate elements.

Return STRICT minified JSON only (no markdown prose) with key order: backgroundHex, defaultFontFamily, texts, imagePatches, containers, connectors.`;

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

function normFont(f: unknown, fallback: FontFamilyKind): FontFamilyKind {
  if (f === "serif" || f === "sans" || f === "math" || f === "mono" || f === "cjk") {
    return f;
  }
  return fallback;
}

function normDash(d: unknown, fallback: DashKind = "solid"): DashKind {
  if (d === "none" || d === "solid" || d === "dash" || d === "lgDash" || d === "dot") {
    return d;
  }
  if (d === "dashed") return "dash";
  if (d === "dotted") return "dot";
  return fallback;
}

function normArrow(a: unknown, fallback: ArrowKind = "none"): ArrowKind {
  if (a === true || a === "triangle" || a === "stealth" || a === "arrow") return "triangle";
  if (a === "open") return "open";
  if (a === false || a === "none") return "none";
  return fallback;
}

function snapWaypoints(pts: [number, number][], forceOrthogonal: boolean): [number, number][] {
  if (pts.length < 2) return pts;
  const out: [number, number][] = pts.map(([x, y]) => [
    clamp(Math.round(x), 0, 1000),
    clamp(Math.round(y), 0, 1000),
  ]);

  // For genuine straight lines (including short diagonal graph/MLP edges!), ONLY snap when
  // nearly axis-aligned (< ~3.5° tilt AND <= 4 units) so real diagonals are NEVER flattened!
  for (let i = 1; i < out.length; i++) {
    const [px, py] = out[i - 1];
    const [cx, cy] = out[i];
    const dx = Math.abs(cx - px);
    const dy = Math.abs(cy - py);
    if (forceOrthogonal) {
      const snapThresh = 24;
      if (dy <= snapThresh && dx > dy * 2.2) {
        out[i][1] = py;
      } else if (dx <= snapThresh && dy > dx * 2.2) {
        out[i][0] = px;
      } else if (dx > snapThresh && dy > snapThresh) {
        out.splice(i, 0, [cx, py]);
        i++;
      }
    } else {
      if (dy <= 4 && dx > dy * 16) {
        out[i][1] = py;
      } else if (dx <= 4 && dy > dx * 16) {
        out[i][0] = px;
      }
    }
  }
  return out;
}

const VALID_CONTAINER_SHAPES = new Set<ContainerShapeKind>([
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

function normContainerShape(s: unknown): ContainerShapeKind {
  if (typeof s === "string" && VALID_CONTAINER_SHAPES.has(s as ContainerShapeKind)) {
    return s as ContainerShapeKind;
  }
  if (s === "circle" || s === "oval") return "ellipse";
  if (s === "cube" || s === "box3d") return "cuboid";
  return "roundRect";
}

export function sanitizeReconstructedScene(raw: Record<string, unknown>): ReconstructedScene {
  const defaultFont = normFont(raw.defaultFontFamily, "sans");
  const rawContainers = Array.isArray(raw.containers) ? raw.containers : [];
  const rawPatches = Array.isArray(raw.imagePatches) ? raw.imagePatches : [];
  const rawConnectors = Array.isArray(raw.connectors) ? raw.connectors : [];
  const rawTexts = Array.isArray(raw.texts) ? raw.texts : [];

  const containers: ReconstructedContainer[] = rawContainers
    .map((c: Record<string, unknown>) => {
      const strokeStyle = normDash(c.strokeStyle, "solid");
      const strokeW = strokeStyle === "none" ? 0 : clamp(Number(c.strokeWidthPt ?? 1.2), 0.5, 4.5);
      const shape = normContainerShape(c.shape);
      const rot = Number(c.rotationDeg ?? 0);
      const wVal = clamp(Number(c.w), 6, 1000);
      const hVal = clamp(Number(c.h), 6, 1000);
      const maxCorner = shape === "roundRect" && (wVal > 40 || hVal > 40) ? 0.22 : 0.45;
      return {
        x: clamp(Number(c.x), 0, 995),
        y: clamp(Number(c.y), 0, 995),
        w: wVal,
        h: hVal,
        shape,
        cornerRadius: clamp(Number(c.cornerRadius ?? (shape === "rect" ? 0 : 0.08)), 0, maxCorner),
        rotationDeg: Number.isFinite(rot) && Math.abs(rot) >= 1 ? clamp(rot, -180, 180) : undefined,
        fillHex: normHex(c.fillHex, "#F8FAFC"),
        fillOpacity: clamp(Number(c.fillOpacity ?? 1), 0, 1),
        strokeHex: normHex(c.strokeHex, "#334155"),
        strokeStyle,
        strokeWidthPt: strokeW,
      };
    })
    .slice(0, 180);

  const imagePatches: ReconstructedPatch[] = rawPatches
    .map((p: Record<string, unknown>) => ({
      x: clamp(Number(p.x), 0, 990),
      y: clamp(Number(p.y), 0, 990),
      w: clamp(Number(p.w), 12, 950),
      h: clamp(Number(p.h), 12, 950),
      label: typeof p.label === "string" ? p.label.slice(0, 60) : undefined,
    }))
    .filter((p) => p.w * p.h < 680_000)
    .slice(0, 36);

  const connectors: ReconstructedConnector[] = [];
  for (const ln of rawConnectors.slice(0, 200) as Record<string, unknown>[]) {
    const cType =
      ln.connectorType === "blockArrow" ||
      ln.connectorType === "bracket" ||
      ln.connectorType === "elbow" ||
      ln.connectorType === "curve"
        ? ln.connectorType
        : "straight";

    const stRaw = normDash(ln.style, "solid");
    const lineStyle: Exclude<DashKind, "none"> = stRaw === "none" ? "solid" : stRaw;

    if (cType === "blockArrow" || cType === "bracket") {
      connectors.push({
        connectorType: cType,
        x: clamp(Number(ln.x ?? 0), 0, 990),
        y: clamp(Number(ln.y ?? 0), 0, 990),
        w: clamp(Number(ln.w ?? 40), 6, 900),
        h: clamp(Number(ln.h ?? 40), 6, 900),
        direction: (ln.direction as ReconstructedConnector["direction"]) || "right",
        colorHex: normHex(ln.colorHex, "#334155"),
        fillHex: normHex(ln.fillHex ?? ln.colorHex, "#CBD5E1"),
        style: lineStyle,
        widthPt: clamp(Number(ln.widthPt ?? (cType === "blockArrow" ? 0 : 1.25)), 0, 4),
        startArrow: "none",
        endArrow: "none",
      });
    } else {
      let pts: [number, number][] = [];
      if (Array.isArray(ln.points) && ln.points.length >= 2) {
        pts = ln.points
          .filter((p): p is [number, number] => Array.isArray(p) && p.length >= 2)
          .map((p) => [Number(p[0]), Number(p[1])]);
      } else if (
        ln.x1 !== undefined &&
        ln.y1 !== undefined &&
        ln.x2 !== undefined &&
        ln.y2 !== undefined
      ) {
        pts = [
          [Number(ln.x1), Number(ln.y1)],
          [Number(ln.x2), Number(ln.y2)],
        ];
      }
      if (pts.length >= 2) {
        const isCurve = cType === "curve";
        const snapped = isCurve
          ? pts.map(([x, y]) => [clamp(Math.round(x), 0, 1000), clamp(Math.round(y), 0, 1000)] as [number, number])
          : snapWaypoints(pts, cType === "elbow" || pts.length > 2);
        connectors.push({
          connectorType: isCurve ? "curve" : snapped.length > 2 ? "elbow" : "straight",
          points: snapped,
          colorHex: normHex(ln.colorHex, "#1E293B"),
          style: lineStyle,
          widthPt: clamp(Number(ln.widthPt ?? 1.1), 0.6, 4.0),
          startArrow: normArrow(ln.startArrow, "none"),
          endArrow: normArrow(ln.endArrow, "none"),
        });
      }
    }
  }

  const cjkRe = /[\u4e00-\u9fa5]/;
  const texts: ReconstructedText[] = rawTexts
    .filter((t: Record<string, unknown>) => typeof t.text === "string" && t.text.trim().length > 0)
    .map((t: Record<string, unknown>) => {
      const txt = String(t.text).trim();
      const fam = cjkRe.test(txt) ? "cjk" : normFont(t.fontFamily, defaultFont);
      const rotRaw = Number(t.rotationDeg ?? 0);
      let rotClean: number | undefined;
      if (Number.isFinite(rotRaw) && Math.abs(rotRaw) >= 1) {
        if (Math.abs(rotRaw) >= 60 && Math.abs(rotRaw) <= 120) {
          rotClean = rotRaw < 0 ? -90 : 90;
        } else {
          rotClean = clamp(rotRaw, -180, 180);
        }
      }
      return {
        x: clamp(Number(t.x), 0, 990),
        y: clamp(Number(t.y), 0, 990),
        w: clamp(Number(t.w ?? 120), 8, 1000),
        h: clamp(Number(t.h ?? 32), 10, 800),
        text: txt,
        fontFamily: fam,
        fontSizePt: clamp(Number(t.fontSizePt ?? 10.5), 6.0, 22),
        colorHex: normHex(t.colorHex, "#0F172A"),
        bold: Boolean(t.bold),
        italic: Boolean(t.italic),
        align: (t.align === "left" || t.align === "right" ? t.align : "center") as
          | "left"
          | "center"
          | "right",
        rotationDeg: rotClean,
      };
    })
    .slice(0, 220);

  return {
    backgroundHex: normHex(raw.backgroundHex, "#FFFFFF"),
    defaultFontFamily: defaultFont,
    containers,
    imagePatches,
    connectors,
    texts,
  };
}
