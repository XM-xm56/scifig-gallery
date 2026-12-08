import type { ColorSwatch } from "./types";
import type {
  FontFamilyKind,
  ReconstructedScene,
} from "@/app/api/pptx-reconstruct/route";
import {
  safeSlug,
  type PreparedReconstruction,
} from "./scene-reconstruct";
import {
  exportPreparedSceneToVisioViaSkill,
  type VisioSkillExportResult,
} from "./visio-export";
import {
  exportPreparedSceneToPptx,
  type PptxSkillExportResult,
} from "./pptx-ai-export";
import { compileChartToPrimitives } from "./chart-vectorizer";

export type StudioDiagramRole =
  | "motivation"
  | "flowchart"
  | "architecture"
  | "results";

export interface PalettePreset {
  id: string;
  nameZh: string;
  nameEn: string;
  hexes: string[];
}

export const ACADEMIC_PALETTE_PRESETS: PalettePreset[] = [
  {
    id: "mcm-macaron",
    nameZh: "美赛马卡龙",
    nameEn: "MCM Macaron",
    hexes: ["#3B6FB6", "#D97742", "#4E9F6D", "#7A68AE", "#52A8C4"],
  },
  {
    id: "nature-earth",
    nameZh: "Nature 大地",
    nameEn: "Nature Earth",
    hexes: ["#264653", "#2A9D8F", "#D4A037", "#E76F51", "#6D597A"],
  },
  {
    id: "cvpr-glacier",
    nameZh: "CVPR 冰川蓝",
    nameEn: "CVPR Glacier",
    hexes: ["#1E3A8A", "#2563EB", "#0284C7", "#4F46E5", "#475569"],
  },
  {
    id: "morandi-sage",
    nameZh: "莫兰迪绿",
    nameEn: "Morandi Sage",
    hexes: ["#4A6B5D", "#6C9A8B", "#C87D65", "#6B7F9E", "#8D6E63"],
  },
  {
    id: "neurips-violet",
    nameZh: "NeurIPS 青紫",
    nameEn: "NeurIPS Violet",
    hexes: ["#4338CA", "#7C3AED", "#0891B2", "#0F766E", "#D97706"],
  },
  {
    id: "ieee-contrast",
    nameZh: "IEEE 蓝橙",
    nameEn: "IEEE Teal-Amber",
    hexes: ["#005F73", "#0A9396", "#CA6702", "#BB3E03", "#3D5A80"],
  },
];

function clampByte(n: number): number {
  return Math.max(0, Math.min(255, Math.round(n)));
}

function rgbToHex(r: number, g: number, b: number): string {
  const c = (v: number) => clampByte(v).toString(16).padStart(2, "0");
  return `#${c(r)}${c(g)}${c(b)}`.toUpperCase();
}

function hexToRgb(hex: string): [number, number, number] {
  const s = (hex || "").trim().replace(/^#/, "");
  if (!/^[0-9A-Fa-f]{6}$/.test(s)) return [30, 41, 59];
  return [
    parseInt(s.slice(0, 2), 16),
    parseInt(s.slice(2, 4), 16),
    parseInt(s.slice(4, 6), 16),
  ];
}

function rgbToHsl(r: number, g: number, b: number): [number, number, number] {
  const rn = r / 255;
  const gn = g / 255;
  const bn = b / 255;
  const max = Math.max(rn, gn, bn);
  const min = Math.min(rn, gn, bn);
  const l = (max + min) / 2;
  if (max === min) return [0, 0, l];
  const d = max - min;
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
  let h = 0;
  if (max === rn) h = (gn - bn) / d + (gn < bn ? 6 : 0);
  else if (max === gn) h = (bn - rn) / d + 2;
  else h = (rn - gn) / d + 4;
  return [h * 60, s, l];
}

function blendHex(hexA: string, hexB: string, weightA: number): string {
  const [r1, g1, b1] = hexToRgb(hexA);
  const [r2, g2, b2] = hexToRgb(hexB);
  const w = Math.max(0, Math.min(1, weightA));
  return rgbToHex(
    r1 * w + r2 * (1 - w),
    g1 * w + g2 * (1 - w),
    b1 * w + b2 * (1 - w)
  );
}

function lumOfHex(hex: string): number {
  const [r, g, b] = hexToRgb(hex);
  return 0.299 * r + 0.587 * g + 0.114 * b;
}

function ensureRichAccent(hex: string): string {
  const lum = lumOfHex(hex);
  if (lum > 195) {
    return blendHex(hex, "#1E293B", 0.58);
  }
  if (lum < 32) {
    return blendHex(hex, "#3B82F6", 0.72);
  }
  return hex.toUpperCase();
}

export async function extractClientPalette5(
  imageDataUrl: string
): Promise<ColorSwatch[]> {
  return await new Promise<ColorSwatch[]>((resolve) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      const canvas = document.createElement("canvas");
      const size = 160;
      canvas.width = size;
      canvas.height = size;
      const ctx = canvas.getContext("2d", { willReadFrequently: true });
      if (!ctx) {
        resolve(
          ACADEMIC_PALETTE_PRESETS[0].hexes.map((hex) => ({
            hex,
            rgb: hexToRgb(hex),
            ratio: 0.2,
          }))
        );
        return;
      }
      ctx.fillStyle = "#FFFFFF";
      ctx.fillRect(0, 0, size, size);
      ctx.drawImage(img, 0, 0, size, size);
      const data = ctx.getImageData(0, 0, size, size).data;

      const bins = new Map<string, { r: number; g: number; b: number; count: number }>();
      for (let i = 0; i < data.length; i += 4) {
        const r = data[i];
        const g = data[i + 1];
        const b = data[i + 2];
        if (r > 245 && g > 245 && b > 245) continue;
        const key = `${Math.round(r / 18)},${Math.round(g / 18)},${Math.round(b / 18)}`;
        const prev = bins.get(key);
        if (prev) {
          prev.r += r;
          prev.g += g;
          prev.b += b;
          prev.count += 1;
        } else {
          bins.set(key, { r, g, b, count: 1 });
        }
      }

      const candidates = [...bins.values()]
        .map((c) => ({
          rgb: [
            Math.round(c.r / c.count),
            Math.round(c.g / c.count),
            Math.round(c.b / c.count),
          ] as [number, number, number],
          count: c.count,
        }))
        .sort((a, b) => b.count - a.count);

      if (candidates.length === 0) {
        resolve(
          ACADEMIC_PALETTE_PRESETS[0].hexes.map((hex) => ({
            hex,
            rgb: hexToRgb(hex),
            ratio: 0.2,
          }))
        );
        return;
      }

      const picked: { rgb: [number, number, number]; count: number }[] = [];
      for (const cand of candidates) {
        if (picked.length >= 5) break;
        const tooClose = picked.some(
          (p) =>
            Math.hypot(
              p.rgb[0] - cand.rgb[0],
              p.rgb[1] - cand.rgb[1],
              p.rgb[2] - cand.rgb[2]
            ) < 42
        );
        if (!tooClose) picked.push(cand);
      }

      for (const cand of candidates) {
        if (picked.length >= 5) break;
        if (!picked.includes(cand)) picked.push(cand);
      }

      while (picked.length < 5) {
        const fb = hexToRgb(ACADEMIC_PALETTE_PRESETS[0].hexes[picked.length]);
        picked.push({ rgb: fb, count: 1 });
      }

      const total = Math.max(
        1,
        picked.reduce((s, p) => s + p.count, 0)
      );
      resolve(
        picked.slice(0, 5).map((p) => ({
          hex: rgbToHex(p.rgb[0], p.rgb[1], p.rgb[2]),
          rgb: p.rgb,
          ratio: Number((p.count / total).toFixed(3)),
        }))
      );
    };
    img.onerror = () => {
      resolve(
        ACADEMIC_PALETTE_PRESETS[0].hexes.map((hex) => ({
          hex,
          rgb: hexToRgb(hex),
          ratio: 0.2,
        }))
      );
    };
    img.src = imageDataUrl;
  });
}

export function rethemeScenePalette(
  baseScene: ReconstructedScene,
  targetHexes: string[],
  fontOverride: "keep" | "serif" | "sans" = "keep"
): ReconstructedScene {
  const validPalette = (targetHexes || [])
    .filter((h) => /^#?[0-9A-Fa-f]{6}$/.test((h || "").trim()))
    .map((h) => ensureRichAccent(h.startsWith("#") ? h : `#${h}`));

  const accents =
    validPalette.length > 0
      ? validPalette
      : ACADEMIC_PALETTE_PRESETS[0].hexes.map(ensureRichAccent);

  const hueCenters: number[] = [];
  const registerColor = (hex: string) => {
    const [r, g, b] = hexToRgb(hex);
    const [h, s, l] = rgbToHsl(r, g, b);
    if (s < 0.1 || l > 0.96 || l < 0.08) return;
    const exists = hueCenters.some((hc) => {
      const diff = Math.abs(hc - h);
      return Math.min(diff, 360 - diff) < 34;
    });
    if (!exists) hueCenters.push(h);
  };

  baseScene.containers.forEach((c) => {
    registerColor(c.fillHex);
    registerColor(c.strokeHex);
  });
  baseScene.connectors.forEach((ln) => {
    registerColor(ln.colorHex);
    if (ln.fillHex) registerColor(ln.fillHex);
  });

  const pickAccentForHex = (hex: string, fallbackIdx = 0): string => {
    const [r, g, b] = hexToRgb(hex);
    const [h, s] = rgbToHsl(r, g, b);
    if (s < 0.09 || hueCenters.length === 0) {
      return accents[fallbackIdx % accents.length];
    }
    let bestIdx = 0;
    let bestDist = 999;
    hueCenters.forEach((hc, idx) => {
      const diff = Math.abs(hc - h);
      const d = Math.min(diff, 360 - diff);
      if (d < bestDist) {
        bestDist = d;
        bestIdx = idx;
      }
    });
    return accents[bestIdx % accents.length];
  };

  const nextContainers = baseScene.containers.map((c, idx) => {
    const [fr, fg, fb] = hexToRgb(c.fillHex);
    const [, fs] = rgbToHsl(fr, fg, fb);
    const flum = lumOfHex(c.fillHex);

    const [sr, sg, sb] = hexToRgb(c.strokeHex);
    const [, ss] = rgbToHsl(sr, sg, sb);

    const refHex = fs >= ss ? c.fillHex : c.strokeHex;
    const accent = pickAccentForHex(refHex, idx);

    let nextFill = c.fillHex;
    if (flum > 246 && fs < 0.06) {
      nextFill = "#FFFFFF";
    } else if (flum > 185) {
      const whiteWeight = c.w * c.h > 140000 ? 0.91 : 0.85;
      nextFill = blendHex("#FFFFFF", accent, whiteWeight);
    } else if (flum <= 185 && fs >= 0.08) {
      nextFill = blendHex(accent, "#0F172A", 0.86);
    } else {
      nextFill = blendHex("#334155", accent, 0.72);
    }

    let nextStroke = c.strokeHex;
    if (ss < 0.08 && lumOfHex(c.strokeHex) < 95) {
      nextStroke = blendHex("#1E293B", accent, 0.75);
    } else if (ss < 0.08 && lumOfHex(c.strokeHex) > 195) {
      nextStroke = blendHex("#CBD5E1", accent, 0.72);
    } else {
      nextStroke = blendHex(accent, "#0F172A", 0.8);
    }

    return {
      ...c,
      fillHex: nextFill,
      strokeHex: nextStroke,
    };
  });

  const sortedForBgLookup = [...nextContainers].sort(
    (a, b) => a.w * a.h - b.w * b.h
  );

  const nextConnectors = baseScene.connectors.map((ln, idx) => {
    const [cr, cg, cb] = hexToRgb(ln.colorHex);
    const [, cs] = rgbToHsl(cr, cg, cb);
    const accent = pickAccentForHex(ln.fillHex || ln.colorHex, idx);

    const nextStroke =
      cs < 0.12
        ? blendHex("#334155", accents[0], 0.78)
        : blendHex(accent, "#1E293B", 0.76);

    const nextFill = ln.fillHex
      ? blendHex("#FFFFFF", accent, 0.64)
      : undefined;

    return {
      ...ln,
      colorHex: nextStroke,
      ...(nextFill ? { fillHex: nextFill } : {}),
    };
  });

  const nextTexts = baseScene.texts.map((t) => {
    const cx = t.x + t.w / 2;
    const cy = t.y + t.h / 2;
    const host = sortedForBgLookup.find(
      (c) =>
        c.fillOpacity > 0.25 &&
        cx >= c.x &&
        cx <= c.x + c.w &&
        cy >= c.y &&
        cy <= c.y + c.h
    );
    const hostLum = host ? lumOfHex(host.fillHex) : 255;

    const [tr, tg, tb] = hexToRgb(t.colorHex);
    const [, ts] = rgbToHsl(tr, tg, tb);
    const hasCjk = /[\u4e00-\u9fff]/.test(t.text);

    let nextColor = t.colorHex;
    if (hostLum < 138) {
      nextColor = "#FFFFFF";
    } else if (ts > 0.22 && lumOfHex(t.colorHex) < 195) {
      const accent = pickAccentForHex(t.colorHex, 0);
      nextColor = blendHex(accent, "#0F172A", 0.72);
    } else {
      nextColor = "#0F172A";
    }

    let nextFont: FontFamilyKind = t.fontFamily;
    if (
      fontOverride !== "keep" &&
      t.fontFamily !== "math" &&
      t.fontFamily !== "mono" &&
      !hasCjk
    ) {
      nextFont = fontOverride;
    }

    return {
      ...t,
      colorHex: nextColor,
      fontFamily: nextFont,
    };
  });

  return {
    ...baseScene,
    backgroundHex: "#FFFFFF",
    containers: nextContainers,
    connectors: nextConnectors,
    texts: nextTexts,
  };
}

function svgEsc(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function svgFontStack(kind: FontFamilyKind): string {
  switch (kind) {
    case "serif":
      return "'Times New Roman', 'Cambria', 'Noto Serif SC', 'Songti SC', Georgia, serif";
    case "math":
      return "'Cambria Math', 'Times New Roman', serif";
    case "mono":
      return "'Consolas', 'JetBrains Mono', monospace";
    case "cjk":
      return "'Microsoft YaHei', 'PingFang SC', 'Noto Sans SC', sans-serif";
    case "sans":
    default:
      return "'Arial', 'Helvetica Neue', 'Microsoft YaHei', sans-serif";
  }
}

function buildBlockArrowPoints(
  x: number,
  y: number,
  w: number,
  h: number,
  dir: string
): string {
  const headW = Math.min(w * 0.44, Math.max(w * 0.28, h * 0.48));
  const headH = Math.min(h * 0.44, Math.max(h * 0.28, w * 0.48));
  if (dir === "left") {
    const sx = x + headW;
    const sy1 = y + h * 0.24;
    const sy2 = y + h * 0.76;
    return `${x},${y + h / 2} ${sx},${y} ${sx},${sy1} ${x + w},${sy1} ${x + w},${sy2} ${sx},${sy2} ${sx},${y + h}`;
  }
  if (dir === "down") {
    const sy = y + h - headH;
    const sx1 = x + w * 0.24;
    const sx2 = x + w * 0.76;
    return `${sx1},${y} ${sx2},${y} ${sx2},${sy} ${x + w},${sy} ${x + w / 2},${y + h} ${x},${sy} ${sx1},${sy}`;
  }
  if (dir === "up") {
    const sy = y + headH;
    const sx1 = x + w * 0.24;
    const sx2 = x + w * 0.76;
    return `${x + w / 2},${y} ${x + w},${sy} ${sx2},${sy} ${sx2},${y + h} ${sx1},${y + h} ${sx1},${sy} ${x},${sy}`;
  }
  const sx = x + w - headW;
  const sy1 = y + h * 0.24;
  const sy2 = y + h * 0.76;
  return `${x},${sy1} ${sx},${sy1} ${sx},${y} ${x + w},${y + h / 2} ${sx},${y + h} ${sx},${sy2} ${x},${sy2}`;
}

function buildBracketPath(
  x: number,
  y: number,
  w: number,
  h: number,
  dir: string
): string {
  const midX = x + w / 2;
  const midY = y + h / 2;
  if (dir === "topBracket") {
    return `M ${x} ${y + h} L ${x} ${y} L ${x + w} ${y} L ${x + w} ${y + h}`;
  }
  if (dir === "bottomBracket") {
    return `M ${x} ${y} L ${x} ${y + h} L ${x + w} ${y + h} L ${x + w} ${y}`;
  }
  if (dir === "topBrace") {
    const r = Math.min(h * 0.48, w * 0.08, 12);
    const spineY = y + h * 0.5;
    return (
      `M ${x} ${y + h} Q ${x} ${spineY} ${x + r} ${spineY} ` +
      `L ${midX - r} ${spineY} Q ${midX} ${spineY} ${midX} ${y} ` +
      `Q ${midX} ${spineY} ${midX + r} ${spineY} ` +
      `L ${x + w - r} ${spineY} Q ${x + w} ${spineY} ${x + w} ${y + h}`
    );
  }
  if (dir === "bottomBrace") {
    const r = Math.min(h * 0.48, w * 0.08, 12);
    const spineY = y + h * 0.5;
    return (
      `M ${x} ${y} Q ${x} ${spineY} ${x + r} ${spineY} ` +
      `L ${midX - r} ${spineY} Q ${midX} ${spineY} ${midX} ${y + h} ` +
      `Q ${midX} ${spineY} ${midX + r} ${spineY} ` +
      `L ${x + w - r} ${spineY} Q ${x + w} ${spineY} ${x + w} ${y}`
    );
  }
  const r = Math.min(w * 0.48, h * 0.12, 10);
  if (dir === "rightBracket") {
    return `M ${x} ${y} L ${x + w} ${y} L ${x + w} ${y + h} L ${x} ${y + h}`;
  }
  if (dir === "leftBracket") {
    return `M ${x + w} ${y} L ${x} ${y} L ${x} ${y + h} L ${x + w} ${y + h}`;
  }
  if (dir === "rightBrace") {
    const spine = x + w * 0.5;
    return (
      `M ${x} ${y} Q ${spine} ${y} ${spine} ${y + r} ` +
      `L ${spine} ${midY - r} Q ${spine} ${midY} ${x + w} ${midY} ` +
      `Q ${spine} ${midY} ${spine} ${midY + r} ` +
      `L ${spine} ${y + h - r} Q ${spine} ${y + h} ${x} ${y + h}`
    );
  }
  const spine = x + w * 0.5;
  return (
    `M ${x + w} ${y} Q ${spine} ${y} ${spine} ${y + r} ` +
    `L ${spine} ${midY - r} Q ${spine} ${midY} ${x} ${midY} ` +
    `Q ${spine} ${midY} ${spine} ${midY + r} ` +
    `L ${spine} ${y + h - r} Q ${spine} ${y + h} ${x + w} ${y + h}`
  );
}

const SVG_LATEX_MAP: Record<string, string> = {
  "\\mathcal{L}": "ℒ",
  "\\mathcal{G}": "𝒢",
  "\\mathcal{D}": "𝒟",
  "\\mathcal{X}": "𝒳",
  "\\mathcal{F}": "ℱ",
  "\\times": "×",
  "\\cdot": "·",
  "\\alpha": "α",
  "\\beta": "β",
  "\\gamma": "γ",
  "\\sigma": "σ",
  "\\theta": "θ",
  "\\lambda": "λ",
  "\\oplus": "⊕",
  "\\otimes": "⊗",
  "\\odot": "⊙",
  "\\sum": "∑",
};

function renderMathLineToSvgInner(rawLine: string, fontSize: number): string {
  let s = rawLine || " ";
  for (const [k, v] of Object.entries(SVG_LATEX_MAP)) {
    if (s.includes(k)) s = s.split(k).join(v);
  }
  if (!s.includes("_") && !s.includes("^")) {
    return svgEsc(s);
  }
  const re =
    /([A-Za-z\u00C0-\u024F\u0370-\u03FF\u2100-\u214F\uD835][\u0300-\u036F\uDC00-\uDFFF]?)(?:_(?:\{([^}]+)\}|([A-Za-z0-9,\u0370-\u03FF]{1,6}))|\^(?:\{([^}]+)\}|([A-Za-z0-9×+\-\u0370-\u03FF]{1,6})))/g;
  let out = "";
  let cur = 0;
  let m: RegExpExecArray | null;
  const subSize = (fontSize * 0.72).toFixed(2);
  while ((m = re.exec(s)) !== null) {
    // Skip snake_case identifiers like multi_head
    if (
      m.index >= 2 &&
      /[A-Za-z]/.test(s[m.index - 1]) &&
      /[A-Za-z]/.test(s[m.index - 2])
    ) {
      continue;
    }
    if (m.index > cur) {
      out += svgEsc(s.slice(cur, m.index));
    }
    out += svgEsc(m[1]);
    const subV = m[2] ?? m[3];
    const supV = m[4] ?? m[5];
    if (subV !== undefined) {
      out += `<tspan font-size="${subSize}" baseline-shift="sub" font-style="${/^[A-Za-z,]{1,4}$/.test(subV) ? "italic" : "normal"}">${svgEsc(subV)}</tspan>`;
    } else if (supV !== undefined) {
      out += `<tspan font-size="${subSize}" baseline-shift="super">${svgEsc(supV)}</tspan>`;
    }
    cur = m.index + m[0].length;
  }
  if (cur < s.length) {
    out += svgEsc(s.slice(cur));
  }
  return out || svgEsc(s);
}

export function renderSceneToSvgString(
  scene: ReconstructedScene,
  patchDataUrls: (string | null)[] = [],
  slideW = 13.333,
  slideH = 7.5
): string {
  const unitPerIn = 100;
  const ptToUnit = unitPerIn / 72;
  const svgW = Number((slideW * unitPerIn).toFixed(2));
  const svgH = Number((slideH * unitPerIn).toFixed(2));

  const padX = 0.28 * unitPerIn;
  const padY = 0.24 * unitPerIn;
  const drawW = svgW - padX * 2;
  const drawH = svgH - padY * 2;

  const toX = (nx: number) => Number((padX + (nx / 1000) * drawW).toFixed(2));
  const toY = (ny: number) => Number((padY + (ny / 1000) * drawH).toFixed(2));
  const toW = (nw: number) => Number(Math.max(4, (nw / 1000) * drawW).toFixed(2));
  const toH = (nh: number) => Number(Math.max(4, (nh / 1000) * drawH).toFixed(2));

  const markerDefs = new Map<string, string>();
  const ensureArrowMarker = (
    kind: "triangle" | "open",
    colorHex: string
  ): string => {
    const clean = colorHex.replace(/[^0-9A-Fa-f]/g, "").toUpperCase() || "1E293B";
    const id = `mk_${kind}_${clean}`;
    if (!markerDefs.has(id)) {
      if (kind === "triangle") {
        markerDefs.set(
          id,
          `<marker id="${id}" viewBox="0 0 10 10" refX="8.6" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto-start-reverse">` +
            `<path d="M 0.8 1.4 L 9.4 5 L 0.8 8.6 z" fill="#${clean}"/>` +
            `</marker>`
        );
      } else {
        markerDefs.set(
          id,
          `<marker id="${id}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.4" markerHeight="6.4" orient="auto-start-reverse">` +
            `<path d="M 1.4 1.6 L 8.8 5 L 1.4 8.4" fill="none" stroke="#${clean}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>` +
            `</marker>`
        );
      }
    }
    return `url(#${id})`;
  };

  const dashAttr = (style: "solid" | "dash" | "lgDash" | "dot" | "none", sw: number) => {
    if (style === "lgDash") return ` stroke-dasharray="${(sw * 5.2).toFixed(1)} ${(sw * 2.8).toFixed(1)}"`;
    if (style === "dash") return ` stroke-dasharray="${(sw * 3.4).toFixed(1)} ${(sw * 2.3).toFixed(1)}"`;
    if (style === "dot") return ` stroke-dasharray="${(sw * 1.2).toFixed(1)} ${(sw * 2.1).toFixed(1)}"`;
    return "";
  };

  const bodyParts: string[] = [];

  const bgHex = scene.backgroundHex || "#FFFFFF";
  bodyParts.push(
    `<rect x="0" y="0" width="${svgW}" height="${svgH}" fill="${svgEsc(bgHex)}"/>`
  );

  const sortedContainers = [...scene.containers].sort(
    (a, b) => b.w * b.h - a.w * a.h
  );
  for (const c of sortedContainers) {
    const x = toX(c.x);
    const y = toY(c.y);
    const w = toW(c.w);
    const h = toH(c.h);
    const fillAttr =
      c.fillOpacity <= 0.02
        ? `fill="none"`
        : `fill="${svgEsc(c.fillHex)}" fill-opacity="${Number(c.fillOpacity.toFixed(3))}"`;
    const sw = Number(Math.max(0, c.strokeWidthPt * ptToUnit).toFixed(2));
    const strokeAttr =
      c.strokeStyle === "none" || sw <= 0
        ? `stroke="none"`
        : `stroke="${svgEsc(c.strokeHex)}" stroke-width="${sw}"${dashAttr(c.strokeStyle, sw)}`;

    const rotAttr =
      c.rotationDeg && Math.abs(c.rotationDeg) >= 1
        ? ` transform="rotate(${c.rotationDeg} ${(x + w / 2).toFixed(2)} ${(y + h / 2).toFixed(2)})"`
        : "";

    if (c.shape === "ellipse") {
      bodyParts.push(
        `<ellipse cx="${(x + w / 2).toFixed(2)}" cy="${(y + h / 2).toFixed(2)}" rx="${(w / 2).toFixed(2)}" ry="${(h / 2).toFixed(2)}" ${fillAttr} ${strokeAttr}${rotAttr}/>`
      );
    } else if (c.shape === "diamond") {
      const pts = `${(x + w / 2).toFixed(2)},${y} ${(x + w).toFixed(2)},${(y + h / 2).toFixed(2)} ${(x + w / 2).toFixed(2)},${(y + h).toFixed(2)} ${x},${(y + h / 2).toFixed(2)}`;
      bodyParts.push(`<polygon points="${pts}" ${fillAttr} ${strokeAttr}${rotAttr}/>`);
    } else if (c.shape === "parallelogram") {
      const dx = w * 0.18;
      const pts = `${(x + dx).toFixed(2)},${y} ${(x + w).toFixed(2)},${y} ${(x + w - dx).toFixed(2)},${(y + h).toFixed(2)} ${x},${(y + h).toFixed(2)}`;
      bodyParts.push(`<polygon points="${pts}" ${fillAttr} ${strokeAttr}${rotAttr}/>`);
    } else if (c.shape === "trapezoid") {
      const dx = w * 0.16;
      const pts = `${(x + dx).toFixed(2)},${y} ${(x + w - dx).toFixed(2)},${y} ${(x + w).toFixed(2)},${(y + h).toFixed(2)} ${x},${(y + h).toFixed(2)}`;
      bodyParts.push(`<polygon points="${pts}" ${fillAttr} ${strokeAttr}${rotAttr}/>`);
    } else if (c.shape === "hexagon") {
      const dx = w * 0.18;
      const pts = `${(x + dx).toFixed(2)},${y} ${(x + w - dx).toFixed(2)},${y} ${(x + w).toFixed(2)},${(y + h / 2).toFixed(2)} ${(x + w - dx).toFixed(2)},${(y + h).toFixed(2)} ${(x + dx).toFixed(2)},${(y + h).toFixed(2)} ${x},${(y + h / 2).toFixed(2)}`;
      bodyParts.push(`<polygon points="${pts}" ${fillAttr} ${strokeAttr}${rotAttr}/>`);
    } else if (c.shape === "cylinder") {
      const ry = Math.min(h * 0.18, 16);
      const rx = w / 2;
      const bodyPath =
        `M ${x} ${(y + ry).toFixed(2)} ` +
        `L ${x} ${(y + h - ry).toFixed(2)} ` +
        `A ${rx.toFixed(2)} ${ry.toFixed(2)} 0 0 0 ${(x + w).toFixed(2)} ${(y + h - ry).toFixed(2)} ` +
        `L ${(x + w).toFixed(2)} ${(y + ry).toFixed(2)} Z`;
      bodyParts.push(
        `<g${rotAttr}>` +
          `<path d="${bodyPath}" ${fillAttr} ${strokeAttr}/>` +
          `<ellipse cx="${(x + rx).toFixed(2)}" cy="${(y + ry).toFixed(2)}" rx="${rx.toFixed(2)}" ry="${ry.toFixed(2)}" ${fillAttr} ${strokeAttr}/>` +
          `</g>`
      );
    } else if (c.shape === "cuboid") {
      const dx = Math.min(w * 0.24, 18);
      const dy = Math.min(h * 0.18, 14);
      const topPts = `${x},${(y + dy).toFixed(2)} ${(x + dx).toFixed(2)},${y} ${(x + w).toFixed(2)},${y} ${(x + w - dx).toFixed(2)},${(y + dy).toFixed(2)}`;
      const sidePts = `${(x + w - dx).toFixed(2)},${(y + dy).toFixed(2)} ${(x + w).toFixed(2)},${y} ${(x + w).toFixed(2)},${(y + h - dy).toFixed(2)} ${(x + w - dx).toFixed(2)},${(y + h).toFixed(2)}`;
      bodyParts.push(
        `<g${rotAttr}>` +
          `<rect x="${x}" y="${(y + dy).toFixed(2)}" width="${Math.max(4, w - dx).toFixed(2)}" height="${Math.max(4, h - dy).toFixed(2)}" ${fillAttr} ${strokeAttr}/>` +
          `<polygon points="${topPts}" ${fillAttr} fill-opacity="0.72" ${strokeAttr}/>` +
          `<polygon points="${sidePts}" ${fillAttr} fill-opacity="0.86" ${strokeAttr}/>` +
          `</g>`
      );
    } else {
      const rx =
        c.shape === "roundRect"
          ? Number(
              (
                Math.min(w, h) * Math.min(0.28, Math.max(0, c.cornerRadius ?? 0.07))
              ).toFixed(2)
            )
          : 0;
      const rxAttr = rx > 0.4 ? ` rx="${rx}" ry="${rx}"` : "";
      bodyParts.push(
        `<rect x="${x}" y="${y}" width="${w}" height="${h}"${rxAttr} ${fillAttr} ${strokeAttr}${rotAttr}/>`
      );
    }
  }

  scene.imagePatches.forEach((p, idx) => {
    const href = patchDataUrls[idx];
    if (!href) return;
    bodyParts.push(
      `<image x="${toX(p.x)}" y="${toY(p.y)}" width="${toW(p.w)}" height="${toH(p.h)}" preserveAspectRatio="xMidYMid meet" href="${svgEsc(href)}"/>`
    );
  });

  for (const ln of scene.connectors) {
    const sw = Number(Math.max(0.8, (ln.widthPt || 1.25) * ptToUnit).toFixed(2));
    if (ln.connectorType === "blockArrow") {
      const x = toX(ln.x ?? 0);
      const y = toY(ln.y ?? 0);
      const w = toW(ln.w ?? 40);
      const h = toH(ln.h ?? 36);
      const pts = buildBlockArrowPoints(x, y, w, h, ln.direction || "right");
      const fillHex = ln.fillHex || ln.colorHex || "#CBD5E1";
      const strokeAttr =
        ln.widthPt > 0
          ? `stroke="${svgEsc(ln.colorHex)}" stroke-width="${sw}" stroke-linejoin="round"`
          : `stroke="none"`;
      bodyParts.push(
        `<polygon points="${pts}" fill="${svgEsc(fillHex)}" ${strokeAttr}/>`
      );
    } else if (ln.connectorType === "bracket") {
      const x = toX(ln.x ?? 0);
      const y = toY(ln.y ?? 0);
      const w = Math.max(10, toW(ln.w ?? 18));
      const h = Math.max(18, toH(ln.h ?? 80));
      const d = buildBracketPath(x, y, w, h, ln.direction || "leftBrace");
      bodyParts.push(
        `<path d="${d}" fill="none" stroke="${svgEsc(ln.colorHex)}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"${dashAttr(ln.style, sw)}/>`
      );
    } else if (ln.points && ln.points.length >= 2) {
      const pts = ln.points.map(([nx, ny]) => [toX(nx), toY(ny)] as [number, number]);
      const mStart =
        ln.startArrow !== "none"
          ? ` marker-start="${ensureArrowMarker(ln.startArrow, ln.colorHex)}"`
          : "";
      const mEnd =
        ln.endArrow !== "none"
          ? ` marker-end="${ensureArrowMarker(ln.endArrow, ln.colorHex)}"`
          : "";

      if (ln.connectorType === "curve" && pts.length >= 2) {
        // Silky-smooth Catmull-Rom -> Cubic Bezier SVG path
        let d = `M ${pts[0][0]} ${pts[0][1]}`;
        if (pts.length === 2) {
          const [x0, y0] = pts[0];
          const [x1, y1] = pts[1];
          const c1x = Number((x0 + (x1 - x0) * 0.35).toFixed(2));
          const c1y = Number((y0 + (y1 - y0) * 0.15).toFixed(2));
          const c2x = Number((x0 + (x1 - x0) * 0.65).toFixed(2));
          const c2y = Number((y0 + (y1 - y0) * 0.85).toFixed(2));
          d += ` C ${c1x} ${c1y}, ${c2x} ${c2y}, ${x1} ${y1}`;
        } else {
          const t = 1 / 6;
          for (let i = 0; i < pts.length - 1; i++) {
            const p0 = pts[i > 0 ? i - 1 : i];
            const p1 = pts[i];
            const p2 = pts[i + 1];
            const p3 = pts[i + 2 < pts.length ? i + 2 : i + 1];
            const c1x = Number((p1[0] + (p2[0] - p0[0]) * t).toFixed(2));
            const c1y = Number((p1[1] + (p2[1] - p0[1]) * t).toFixed(2));
            const c2x = Number((p2[0] - (p3[0] - p1[0]) * t).toFixed(2));
            const c2y = Number((p2[1] - (p3[1] - p1[1]) * t).toFixed(2));
            d += ` C ${c1x} ${c1y}, ${c2x} ${c2y}, ${p2[0]} ${p2[1]}`;
          }
        }
        bodyParts.push(
          `<path d="${d}" fill="none" stroke="${svgEsc(ln.colorHex)}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"${dashAttr(ln.style, sw)}${mStart}${mEnd}/>`
        );
      } else if (pts.length >= 3) {
        // Smooth rounded-corner orthogonal elbow path
        const radius = 8;
        let d = `M ${pts[0][0]} ${pts[0][1]}`;
        for (let i = 1; i < pts.length - 1; i++) {
          const prev = pts[i - 1];
          const cur = pts[i];
          const next = pts[i + 1];
          const d1 = Math.hypot(prev[0] - cur[0], prev[1] - cur[1]);
          const d2 = Math.hypot(next[0] - cur[0], next[1] - cur[1]);
          const r = Math.min(radius, d1 * 0.38, d2 * 0.38);
          if (r < 1.5) {
            d += ` L ${cur[0]} ${cur[1]}`;
          } else {
            const ex = Number((cur[0] + ((prev[0] - cur[0]) / d1) * r).toFixed(2));
            const ey = Number((cur[1] + ((prev[1] - cur[1]) / d1) * r).toFixed(2));
            const ox = Number((cur[0] + ((next[0] - cur[0]) / d2) * r).toFixed(2));
            const oy = Number((cur[1] + ((next[1] - cur[1]) / d2) * r).toFixed(2));
            d += ` L ${ex} ${ey} Q ${cur[0]} ${cur[1]} ${ox} ${oy}`;
          }
        }
        d += ` L ${pts[pts.length - 1][0]} ${pts[pts.length - 1][1]}`;
        bodyParts.push(
          `<path d="${d}" fill="none" stroke="${svgEsc(ln.colorHex)}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"${dashAttr(ln.style, sw)}${mStart}${mEnd}/>`
        );
      } else {
        const ptsStr = pts.map(([x, y]) => `${x},${y}`).join(" ");
        bodyParts.push(
          `<polyline points="${ptsStr}" fill="none" stroke="${svgEsc(ln.colorHex)}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"${dashAttr(ln.style, sw)}${mStart}${mEnd}/>`
        );
      }
    }
  }

  for (const t of scene.texts) {
    const x = toX(t.x);
    const y = toY(t.y);
    const w = toW(t.w);
    const h = toH(t.h);
    const fontSize = Number((t.fontSizePt * ptToUnit).toFixed(2));
    const lineHeight = fontSize * 1.3;
    const lines = t.text.split(/\r?\n/);

    const anchor =
      t.align === "left" ? "start" : t.align === "right" ? "end" : "middle";
    const anchorX =
      t.align === "left"
        ? Number((x + 6).toFixed(2))
        : t.align === "right"
          ? Number((x + w - 6).toFixed(2))
          : Number((x + w / 2).toFixed(2));

    const totalTextH = lines.length * lineHeight;
    const firstBaselineY = Number(
      (y + (h - totalTextH) / 2 + fontSize * 0.85).toFixed(2)
    );

    const tspans = lines
      .map((line, i) => {
        const dyAttr = i === 0 ? `y="${firstBaselineY}"` : `dy="${lineHeight.toFixed(2)}"`;
        return `<tspan x="${anchorX}" ${dyAttr}>${renderMathLineToSvgInner(line || " ", fontSize)}</tspan>`;
      })
      .join("");

    const rotTextAttr =
      t.rotationDeg && Math.abs(t.rotationDeg) >= 1
        ? ` transform="rotate(${t.rotationDeg} ${(x + w / 2).toFixed(2)} ${(y + h / 2).toFixed(2)})"`
        : "";

    bodyParts.push(
      `<text font-family="${svgEsc(svgFontStack(t.fontFamily))}" font-size="${fontSize}" fill="${svgEsc(t.colorHex)}" font-weight="${t.bold ? "700" : "500"}" font-style="${t.italic ? "italic" : "normal"}" text-anchor="${anchor}"${rotTextAttr}>${tspans}</text>`
    );
  }

  const defsBlock =
    markerDefs.size > 0 ? `<defs>${[...markerDefs.values()].join("")}</defs>` : "";

  return (
    `<?xml version="1.0" encoding="UTF-8"?>` +
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${svgW} ${svgH}" width="100%" height="100%" style="max-width:100%;height:auto;display:block;">` +
    defsBlock +
    bodyParts.join("") +
    `</svg>`
  );
}

export async function svgToPngDataUrl(
  svgString: string,
  slideW = 13.333,
  slideH = 7.5
): Promise<string> {
  return await new Promise<string>((resolve) => {
    const targetW = 1800;
    const targetH = Math.max(600, Math.round((targetW * slideH) / slideW));
    const blob = new Blob([svgString], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = targetW;
      canvas.height = targetH;
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        URL.revokeObjectURL(url);
        resolve("");
        return;
      }
      ctx.fillStyle = "#FFFFFF";
      ctx.fillRect(0, 0, targetW, targetH);
      ctx.drawImage(img, 0, 0, targetW, targetH);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/png"));
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      resolve("");
    };
    img.src = url;
  });
}

function triggerDownload(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

export async function exportStudioVisio(
  prep: PreparedReconstruction,
  docTitle: string
): Promise<VisioSkillExportResult> {
  let refDataUrl = prep.fullImageDataUrl;
  if (!refDataUrl) {
    const svg = renderSceneToSvgString(
      prep.scene,
      prep.patchDataUrls,
      prep.slideW,
      prep.slideH
    );
    refDataUrl = await svgToPngDataUrl(svg, prep.slideW, prep.slideH);
  }
  const stem = `SciFig_Studio_${safeSlug(docTitle)}`;
  return await exportPreparedSceneToVisioViaSkill(
    { ...prep, fullImageDataUrl: refDataUrl },
    docTitle || "SciFig Studio Diagram",
    stem
  );
}

export async function exportStudioPptx(
  prep: PreparedReconstruction,
  docTitle: string
): Promise<PptxSkillExportResult> {
  let refDataUrl = prep.fullImageDataUrl;
  if (!refDataUrl) {
    const svg = renderSceneToSvgString(
      prep.scene,
      prep.patchDataUrls,
      prep.slideW,
      prep.slideH
    );
    refDataUrl = await svgToPngDataUrl(svg, prep.slideW, prep.slideH);
  }
  const stem = `SciFig_Studio_${safeSlug(docTitle)}`;
  return await exportPreparedSceneToPptx(
    { ...prep, fullImageDataUrl: refDataUrl },
    docTitle || "SciFig Studio Editable PPTX",
    stem
  );
}

export function exportStudioSvg(
  svgString: string,
  docTitle: string
): { fileName: string } {
  const blob = new Blob([svgString], { type: "image/svg+xml;charset=utf-8" });
  const fileName = `SciFig_Studio_${safeSlug(docTitle)}.svg`;
  triggerDownload(blob, fileName);
  return { fileName };
}

export const SAMPLE_PAPER_INPUTS: Record<
  StudioDiagramRole,
  { title: string; abstractAndMethod: string }
> = {
  motivation: {
    title:
      "Physics-Informed Spatio-Temporal Graph Transformer for Resilient Grid Dispatch",
    abstractAndMethod:
      "Pure black-box deep models achieve fast inference but violate AC conservation under extreme weather. Classical numerical PDE/OPF solvers guarantee feasibility yet suffer from O(N^3) latency. We propose Pi-STGT, embedding differentiable Kirchhoff manifold projection inside sparse spatio-temporal attention for 42x faster zero-violation dispatch.",
  },
  flowchart: {
    title:
      "Coupled Ecological-Economic Optimization & Policy Evaluation Framework",
    abstractAndMethod:
      "Phase I assimilates satellite remote sensing and climate series via Kalman alignment and Entropy-TOPSIS weighting. Phase II formulates a coupled Lotka-Volterra ODE and spatial spillover graph network calibrated by Bayesian MCMC. Phase III solves NSGA-III multi-objective Pareto optimization with Sobol sensitivity closed-loop feedback.",
  },
  architecture: {
    title:
      "GeoCross-Net: Cross-Modal Geometry-Semantic Transformer Architecture",
    abstractAndMethod:
      "Multi-view RGB images and 3D LiDAR point clouds are encoded by Swin-T and Sparse Voxel backbones into semantic tokens F_vis and geometric tokens F_geo. A Deformable Cross-Attention bottleneck with uncertainty gating fuses both streams to drive 3D Semantic Occupancy and Trajectory heads under joint loss L_total.",
  },
  results: {
    title:
      "Kinematics-Residual Networks: Horizon Rollout & Benchmark Evaluation",
    abstractAndMethod:
      "Across rollout horizons H=8, 16, 24, 32, unconstrained DDIM world models exhibit 4.82x kinematic residual growth (0.022 to 0.108), whereas Kinematics-Residual projection maintains physical consistency (2.0e-4 residual, -99.8%) and reduces proprioceptive rollout error by 4.2% at H=16 and 8.3% at H=32 without degrading visual depth quality.",
  },
};

const MOTIVATION_CHART_1 = compileChartToPrimitives(
  {
    x: 686,
    y: 138,
    w: 278,
    h: 386,
    chartType: "line",
    title: "Rollout Drift vs. Horizon",
    badgeText: "4.82× vs 0",
    categories: ["H=8", "H=16", "H=24", "H=32"],
    series: [
      { name: "Baseline", values: [0.022, 0.048, 0.079, 0.108], style: "dash" },
      { name: "Ours", values: [0.0002, 0.0002, 0.0002, 0.0002], style: "solid" },
    ],
  },
  ["#3B6FB6", "#D97742", "#4E9F6D", "#7A68AE", "#52A8C4"],
  "serif"
);

const MOTIVATION_CHART_2 = compileChartToPrimitives(
  {
    x: 686,
    y: 552,
    w: 278,
    h: 380,
    chartType: "groupedBar",
    title: "Prediction Error ↓",
    badgeText: "↓ 8.3%",
    categories: ["H=16", "H=32", "Resid."],
    series: [
      { name: "Baseline", values: [0.42, 0.68, 0.11] },
      { name: "Ours", values: [0.39, 0.61, 0.002] },
    ],
  },
  ["#3B6FB6", "#D97742", "#4E9F6D", "#7A68AE", "#52A8C4"],
  "serif"
);

const RESULTS_CHART_1 = compileChartToPrimitives(
  {
    x: 24,
    y: 136,
    w: 462,
    h: 400,
    chartType: "line",
    title: "(a) Kinematic Residual Across Horizons",
    badgeText: "↓ 99.8%",
    categories: ["H=8", "H=16", "H=24", "H=32"],
    series: [
      { name: "DDIM Rollout", values: [0.022, 0.051, 0.082, 0.108], style: "dash" },
      { name: "Ours (Projected)", values: [0.0002, 0.0002, 0.0002, 0.0002], style: "solid" },
    ],
  },
  ["#3B6FB6", "#D97742", "#4E9F6D", "#7A68AE", "#52A8C4"],
  "serif"
);

const RESULTS_CHART_2 = compileChartToPrimitives(
  {
    x: 510,
    y: 136,
    w: 466,
    h: 400,
    chartType: "groupedBar",
    title: "(b) Multi-Horizon Proprioceptive Error",
    badgeText: "↓ 8.3% @ H=32",
    categories: ["H=8", "H=16", "H=24", "H=32"],
    series: [
      { name: "Unconstrained", values: [0.19, 0.36, 0.54, 0.72] },
      { name: "Ours", values: [0.18, 0.34, 0.50, 0.66] },
    ],
  },
  ["#3B6FB6", "#D97742", "#4E9F6D", "#7A68AE", "#52A8C4"],
  "serif"
);

const RESULTS_CHART_3 = compileChartToPrimitives(
  {
    x: 24,
    y: 562,
    w: 580,
    h: 396,
    chartType: "horizBar",
    title: "(c) Component Ablation (Consistency Score ↑)",
    badgeText: "+18.4 pt",
    categories: ["Vanilla DDIM", "+ Soft Loss", "+ Anchor Φ", "Ours (Full)"],
    series: [{ name: "Score", values: [76.2, 83.5, 90.8, 94.6] }],
  },
  ["#3B6FB6", "#D97742", "#4E9F6D", "#7A68AE", "#52A8C4"],
  "serif"
);

export const DEMO_STUDIO_SCENES: Record<
  StudioDiagramRole,
  {
    title: string;
    scene: ReconstructedScene;
  }
> = {
  motivation: {
    title: SAMPLE_PAPER_INPUTS.motivation.title,
    scene: {
      backgroundHex: "#FFFFFF",
      defaultFontFamily: "serif",
      containers: [
        // (a) Top-Left Compact Failure Mode Strip (Asymmetric 2-Row + Right Evidence!)
        {
          x: 18,
          y: 32,
          w: 632,
          h: 296,
          shape: "roundRect",
          fillHex: "#FDF4F0",
          fillOpacity: 0.78,
          strokeHex: "#D97742",
          strokeWidthPt: 1.5,
          strokeStyle: "lgDash",
          cornerRadius: 0.05,
        },
        {
          x: 34,
          y: 48,
          w: 280,
          h: 50,
          shape: "roundRect",
          fillHex: "#C85A32",
          fillOpacity: 1,
          strokeHex: "#C85A32",
          strokeWidthPt: 0,
          strokeStyle: "none",
          cornerRadius: 0.12,
        },
        {
          x: 38,
          y: 132,
          w: 112,
          h: 158,
          shape: "cuboid",
          fillHex: "#FFFFFF",
          fillOpacity: 0.96,
          strokeHex: "#D97742",
          strokeWidthPt: 1.3,
          strokeStyle: "solid",
        },
        {
          x: 196,
          y: 140,
          w: 176,
          h: 146,
          shape: "trapezoid",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#D97742",
          strokeWidthPt: 1.35,
          strokeStyle: "solid",
        },
        {
          x: 422,
          y: 134,
          w: 210,
          h: 156,
          shape: "roundRect",
          fillHex: "#FCE6DC",
          fillOpacity: 0.98,
          strokeHex: "#C85A32",
          strokeWidthPt: 1.45,
          strokeStyle: "dash",
          cornerRadius: 0.08,
        },
        // (b) Bottom-Left Wide Centerpiece: Proposed Physics-Residual Anchor Architecture
        {
          x: 18,
          y: 362,
          w: 632,
          h: 602,
          shape: "roundRect",
          fillHex: "#EEF4FB",
          fillOpacity: 0.8,
          strokeHex: "#3B6FB6",
          strokeWidthPt: 1.6,
          strokeStyle: "lgDash",
          cornerRadius: 0.04,
        },
        {
          x: 34,
          y: 382,
          w: 388,
          h: 52,
          shape: "roundRect",
          fillHex: "#2B5B9E",
          fillOpacity: 1,
          strokeHex: "#2B5B9E",
          strokeWidthPt: 0,
          strokeStyle: "none",
          cornerRadius: 0.12,
        },
        // Input 3D Graph Tensor
        {
          x: 36,
          y: 556,
          w: 102,
          h: 210,
          shape: "cuboid",
          fillHex: "#DBEAFE",
          fillOpacity: 0.96,
          strokeHex: "#3B6FB6",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
        },
        // Upper Branch: Sparse Graph Transformer Residual
        {
          x: 178,
          y: 472,
          w: 162,
          h: 138,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#3B6FB6",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.08,
        },
        // Lower Branch: Differentiable Physics Anchor
        {
          x: 178,
          y: 724,
          w: 162,
          h: 138,
          shape: "roundRect",
          fillHex: "#E0F2FE",
          fillOpacity: 0.98,
          strokeHex: "#0284C7",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.08,
        },
        // Circular Fusion Operator (⊕)
        {
          x: 374,
          y: 626,
          w: 36,
          h: 64,
          shape: "ellipse",
          fillHex: "#FFFFFF",
          fillOpacity: 1,
          strokeHex: "#1E3A8A",
          strokeWidthPt: 1.6,
          strokeStyle: "solid",
        },
        // Kirchhoff Manifold Projection Block
        {
          x: 444,
          y: 486,
          w: 186,
          h: 168,
          shape: "roundRect",
          fillHex: "#F3EFFA",
          fillOpacity: 0.98,
          strokeHex: "#7A68AE",
          strokeWidthPt: 1.5,
          strokeStyle: "solid",
          cornerRadius: 0.08,
        },
        // Conservation Gate Diamond
        {
          x: 472,
          y: 704,
          w: 130,
          h: 118,
          shape: "diamond",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#2F7D53",
          strokeWidthPt: 1.45,
          strokeStyle: "solid",
        },
        // Bottom Compact Output Pill
        {
          x: 438,
          y: 860,
          w: 196,
          h: 78,
          shape: "roundRect",
          fillHex: "#DCFCE7",
          fillOpacity: 0.96,
          strokeHex: "#2F7D53",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.12,
        },
        // (c) Right Quantitative Evidence Column (31% width)
        {
          x: 672,
          y: 32,
          w: 310,
          h: 932,
          shape: "roundRect",
          fillHex: "#ECF7F1",
          fillOpacity: 0.78,
          strokeHex: "#4E9F6D",
          strokeWidthPt: 1.5,
          strokeStyle: "lgDash",
          cornerRadius: 0.05,
        },
        {
          x: 690,
          y: 54,
          w: 274,
          h: 62,
          shape: "roundRect",
          fillHex: "#2F7D53",
          fillOpacity: 1,
          strokeHex: "#2F7D53",
          strokeWidthPt: 0,
          strokeStyle: "none",
          cornerRadius: 0.1,
        },
        ...MOTIVATION_CHART_1.containers,
        ...MOTIVATION_CHART_2.containers,
      ],
      imagePatches: [],
      connectors: [
        // Top-left (a) flow
        {
          connectorType: "straight",
          points: [
            [150, 212],
            [196, 212],
          ],
          colorHex: "#C85A32",
          widthPt: 1.5,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "curve",
          points: [
            [372, 212],
            [396, 178],
            [422, 212],
          ],
          colorHex: "#C85A32",
          widthPt: 1.5,
          style: "dash",
          startArrow: "none",
          endArrow: "triangle",
        },
        // Bottom-left (b) dual-branch split from 3D tensor
        {
          connectorType: "curve",
          points: [
            [138, 626],
            [156, 560],
            [178, 540],
          ],
          colorHex: "#3B6FB6",
          widthPt: 1.5,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "curve",
          points: [
            [138, 694],
            [156, 760],
            [178, 792],
          ],
          colorHex: "#0284C7",
          widthPt: 1.5,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        // Merge both branches into ⊕ operator
        {
          connectorType: "curve",
          points: [
            [340, 540],
            [366, 568],
            [382, 626],
          ],
          colorHex: "#3B6FB6",
          widthPt: 1.5,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "curve",
          points: [
            [340, 792],
            [366, 756],
            [382, 690],
          ],
          colorHex: "#0284C7",
          widthPt: 1.5,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        // ⊕ -> Manifold Projection -> Diamond -> Stable Output
        {
          connectorType: "elbow",
          points: [
            [410, 658],
            [426, 658],
            [426, 570],
            [444, 570],
          ],
          colorHex: "#7A68AE",
          widthPt: 1.5,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "straight",
          points: [
            [537, 654],
            [537, 704],
          ],
          colorHex: "#7A68AE",
          widthPt: 1.5,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "straight",
          points: [
            [537, 822],
            [537, 860],
          ],
          colorHex: "#2F7D53",
          widthPt: 1.5,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        // Dashed residual feedback loop from Conservation Gate back to Graph Transformer
        {
          connectorType: "curve",
          points: [
            [472, 763],
            [392, 876],
            [258, 886],
            [258, 858],
          ],
          colorHex: "#7A68AE",
          widthPt: 1.25,
          style: "dash",
          startArrow: "none",
          endArrow: "triangle",
        },
        // Bridge arrow to Right Evidence Panel
        {
          connectorType: "blockArrow",
          direction: "right",
          x: 650,
          y: 470,
          w: 22,
          h: 56,
          colorHex: "#2F7D53",
          fillHex: "#BEE6CF",
          widthPt: 1,
          style: "solid",
          startArrow: "none",
          endArrow: "none",
        },
        ...MOTIVATION_CHART_1.connectors,
        ...MOTIVATION_CHART_2.connectors,
      ],
      texts: [
        {
          text: "(a) Unconstrained Rollout ✗",
          x: 42,
          y: 52,
          w: 264,
          h: 42,
          fontSizePt: 12.5,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#FFFFFF",
          align: "center",
        },
        {
          text: "State\ns_t, a_t",
          x: 38,
          y: 168,
          w: 96,
          h: 96,
          fontSizePt: 11.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Black-Box f_θ\nDirect Rollout",
          x: 204,
          y: 170,
          w: 160,
          h: 90,
          fontSizePt: 11.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Physical Drift (∇·F ≠ 0)\n4.82× Residual Growth",
          x: 430,
          y: 162,
          w: 194,
          h: 100,
          fontSizePt: 11.5,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#9A3412",
          align: "center",
        },
        {
          text: "(b) Pi-STGT: Differentiable Physics-Residual Anchor ✓",
          x: 42,
          y: 386,
          w: 372,
          h: 44,
          fontSizePt: 12.5,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#FFFFFF",
          align: "center",
        },
        {
          text: "X_t\n∈ ℝ^{N×D}",
          x: 38,
          y: 616,
          w: 88,
          h: 100,
          fontSizePt: 11,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#1E3A8A",
          align: "center",
        },
        {
          text: "Sparse Graph Attn\nResidual r_θ(s_t)",
          x: 184,
          y: 496,
          w: 150,
          h: 92,
          fontSizePt: 11.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Physics Anchor\nΦ(s_t, a_t)",
          x: 184,
          y: 748,
          w: 150,
          h: 92,
          fontSizePt: 11.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#0C4A6E",
          align: "center",
        },
        {
          text: "⊕",
          x: 374,
          y: 632,
          w: 36,
          h: 52,
          fontSizePt: 15,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#1E3A8A",
          align: "center",
        },
        {
          text: "Manifold Projection\nΠ_M(Φ + r_θ)",
          x: 452,
          y: 522,
          w: 170,
          h: 98,
          fontSizePt: 11.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#4C1D95",
          align: "center",
        },
        {
          text: "∇·F = 0 ?",
          x: 484,
          y: 740,
          w: 106,
          h: 46,
          fontSizePt: 11,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#14532D",
          align: "center",
        },
        {
          text: "ŝ_{t+1} (Zero Drift)",
          x: 446,
          y: 876,
          w: 180,
          h: 46,
          fontSizePt: 11.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#14532D",
          align: "center",
        },
        {
          text: "ℒ_{phys} Feedback",
          x: 274,
          y: 906,
          w: 150,
          h: 34,
          fontSizePt: 10,
          fontFamily: "math",
          bold: false,
          italic: true,
          colorHex: "#5B21B6",
          align: "center",
        },
        {
          text: "(c) Quantitative Results",
          x: 698,
          y: 62,
          w: 258,
          h: 46,
          fontSizePt: 13.5,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#FFFFFF",
          align: "center",
        },
        ...MOTIVATION_CHART_1.texts,
        ...MOTIVATION_CHART_2.texts,
      ],
    },
  },
  flowchart: {
    title: SAMPLE_PAPER_INPUTS.flowchart.title,
    scene: {
      backgroundHex: "#FFFFFF",
      defaultFontFamily: "serif",
      containers: [
        // Stage I
        {
          x: 18,
          y: 30,
          w: 294,
          h: 840,
          shape: "roundRect",
          fillHex: "#EEF4FB",
          fillOpacity: 0.78,
          strokeHex: "#3B6FB6",
          strokeWidthPt: 1.5,
          strokeStyle: "lgDash",
          cornerRadius: 0.05,
        },
        {
          x: 38,
          y: 54,
          w: 254,
          h: 64,
          shape: "roundRect",
          fillHex: "#3B6FB6",
          fillOpacity: 1,
          strokeHex: "#3B6FB6",
          strokeWidthPt: 0,
          strokeStyle: "none",
          cornerRadius: 0.1,
        },
        {
          x: 40,
          y: 160,
          w: 250,
          h: 195,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#3B6FB6",
          strokeWidthPt: 1.35,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        {
          x: 40,
          y: 398,
          w: 250,
          h: 195,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#3B6FB6",
          strokeWidthPt: 1.35,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        {
          x: 40,
          y: 636,
          w: 250,
          h: 198,
          shape: "roundRect",
          fillHex: "#E1ECF9",
          fillOpacity: 0.98,
          strokeHex: "#3B6FB6",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        // Stage II
        {
          x: 350,
          y: 30,
          w: 300,
          h: 840,
          shape: "roundRect",
          fillHex: "#FDF3EC",
          fillOpacity: 0.78,
          strokeHex: "#D97742",
          strokeWidthPt: 1.5,
          strokeStyle: "lgDash",
          cornerRadius: 0.05,
        },
        {
          x: 370,
          y: 54,
          w: 260,
          h: 64,
          shape: "roundRect",
          fillHex: "#D97742",
          fillOpacity: 1,
          strokeHex: "#D97742",
          strokeWidthPt: 0,
          strokeStyle: "none",
          cornerRadius: 0.1,
        },
        {
          x: 372,
          y: 160,
          w: 256,
          h: 195,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#D97742",
          strokeWidthPt: 1.35,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        {
          x: 372,
          y: 398,
          w: 256,
          h: 195,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#D97742",
          strokeWidthPt: 1.35,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        {
          x: 372,
          y: 636,
          w: 256,
          h: 198,
          shape: "roundRect",
          fillHex: "#FCE7D8",
          fillOpacity: 0.98,
          strokeHex: "#D97742",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        // Stage III
        {
          x: 688,
          y: 30,
          w: 294,
          h: 840,
          shape: "roundRect",
          fillHex: "#ECF7F0",
          fillOpacity: 0.78,
          strokeHex: "#4E9F6D",
          strokeWidthPt: 1.5,
          strokeStyle: "lgDash",
          cornerRadius: 0.05,
        },
        {
          x: 708,
          y: 54,
          w: 254,
          h: 64,
          shape: "roundRect",
          fillHex: "#4E9F6D",
          fillOpacity: 1,
          strokeHex: "#4E9F6D",
          strokeWidthPt: 0,
          strokeStyle: "none",
          cornerRadius: 0.1,
        },
        {
          x: 710,
          y: 160,
          w: 250,
          h: 195,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#4E9F6D",
          strokeWidthPt: 1.35,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        {
          x: 710,
          y: 398,
          w: 250,
          h: 195,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#4E9F6D",
          strokeWidthPt: 1.35,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        {
          x: 710,
          y: 636,
          w: 250,
          h: 198,
          shape: "roundRect",
          fillHex: "#DCF2E5",
          fillOpacity: 0.98,
          strokeHex: "#4E9F6D",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        // Feedback Pill
        {
          x: 335,
          y: 902,
          w: 330,
          h: 62,
          shape: "roundRect",
          fillHex: "#F2EFF9",
          fillOpacity: 0.98,
          strokeHex: "#7A68AE",
          strokeWidthPt: 1.35,
          strokeStyle: "solid",
          cornerRadius: 0.12,
        },
      ],
      imagePatches: [],
      connectors: [
        {
          connectorType: "straight",
          points: [
            [165, 355],
            [165, 398],
          ],
          colorHex: "#3B6FB6",
          widthPt: 1.6,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "straight",
          points: [
            [165, 593],
            [165, 636],
          ],
          colorHex: "#3B6FB6",
          widthPt: 1.6,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "blockArrow",
          direction: "right",
          x: 316,
          y: 462,
          w: 30,
          h: 60,
          colorHex: "#3B6FB6",
          fillHex: "#C5DCF5",
          widthPt: 1,
          style: "solid",
          startArrow: "none",
          endArrow: "none",
        },
        {
          connectorType: "straight",
          points: [
            [500, 355],
            [500, 398],
          ],
          colorHex: "#D97742",
          widthPt: 1.6,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "straight",
          points: [
            [500, 593],
            [500, 636],
          ],
          colorHex: "#D97742",
          widthPt: 1.6,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "blockArrow",
          direction: "right",
          x: 654,
          y: 462,
          w: 30,
          h: 60,
          colorHex: "#D97742",
          fillHex: "#F7D6C1",
          widthPt: 1,
          style: "solid",
          startArrow: "none",
          endArrow: "none",
        },
        {
          connectorType: "straight",
          points: [
            [835, 355],
            [835, 398],
          ],
          colorHex: "#4E9F6D",
          widthPt: 1.6,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "straight",
          points: [
            [835, 593],
            [835, 636],
          ],
          colorHex: "#4E9F6D",
          widthPt: 1.6,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "elbow",
          points: [
            [835, 834],
            [835, 933],
            [665, 933],
          ],
          colorHex: "#7A68AE",
          widthPt: 1.6,
          style: "dash",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "elbow",
          points: [
            [335, 933],
            [165, 933],
            [165, 834],
          ],
          colorHex: "#7A68AE",
          widthPt: 1.6,
          style: "dash",
          startArrow: "none",
          endArrow: "triangle",
        },
      ],
      texts: [
        {
          text: "Phase I: Data Fusion",
          x: 46,
          y: 62,
          w: 238,
          h: 48,
          fontSizePt: 14,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#FFFFFF",
          align: "center",
        },
        {
          text: "Multi-Source Remote Sensing\nMODIS NDVI & Climate",
          x: 54,
          y: 185,
          w: 222,
          h: 145,
          fontSizePt: 12.5,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Kalman State Alignment\nx̂_{t|t} Spatial Kriging",
          x: 54,
          y: 423,
          w: 222,
          h: 145,
          fontSizePt: 12.5,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Entropy-TOPSIS Tensor\nw_j = (1 − e_j) / ∑(1 − e_k)",
          x: 54,
          y: 660,
          w: 222,
          h: 150,
          fontSizePt: 12.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#1E3A8A",
          align: "center",
        },
        {
          text: "Phase II: Coupled Model",
          x: 378,
          y: 62,
          w: 244,
          h: 48,
          fontSizePt: 14,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#FFFFFF",
          align: "center",
        },
        {
          text: "Coupled ODE System\ndE/dt = rE(1−E/K) − αEP",
          x: 386,
          y: 185,
          w: 228,
          h: 145,
          fontSizePt: 12.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Spatial Spillover GNN\nH^(l+1) = σ(D̃^{-1/2}W̃D̃^{-1/2}HΘ)",
          x: 386,
          y: 423,
          w: 228,
          h: 145,
          fontSizePt: 12,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Bayesian MCMC Inference\n2025–2050 Rollout p(θ | X)",
          x: 386,
          y: 660,
          w: 228,
          h: 150,
          fontSizePt: 12.5,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#7C2D12",
          align: "center",
        },
        {
          text: "Phase III: Pareto Decision",
          x: 716,
          y: 62,
          w: 238,
          h: 48,
          fontSizePt: 14,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#FFFFFF",
          align: "center",
        },
        {
          text: "NSGA-III Pareto Frontier\nmax J_eco(u),  min J_cost(u)",
          x: 724,
          y: 185,
          w: 222,
          h: 145,
          fontSizePt: 12.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Sobol Global Sensitivity\n±15% Stress Perturbation",
          x: 724,
          y: 423,
          w: 222,
          h: 145,
          fontSizePt: 12.5,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Graded Policy Roadmap\nRegional Governance KPIs",
          x: 724,
          y: 660,
          w: 222,
          h: 150,
          fontSizePt: 12.5,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#14532D",
          align: "center",
        },
        {
          text: "Closed-Loop Sensitivity Feedback",
          x: 350,
          y: 912,
          w: 300,
          h: 42,
          fontSizePt: 12.5,
          fontFamily: "serif",
          bold: true,
          italic: true,
          colorHex: "#4C1D95",
          align: "center",
        },
      ],
    },
  },
  architecture: {
    title: SAMPLE_PAPER_INPUTS.architecture.title,
    scene: {
      backgroundHex: "#FFFFFF",
      defaultFontFamily: "sans",
      containers: [
        // Encoders
        {
          x: 18,
          y: 32,
          w: 300,
          h: 760,
          shape: "roundRect",
          fillHex: "#EEF4FB",
          fillOpacity: 0.74,
          strokeHex: "#2563EB",
          strokeWidthPt: 1.5,
          strokeStyle: "lgDash",
          cornerRadius: 0.05,
        },
        {
          x: 38,
          y: 54,
          w: 260,
          h: 62,
          shape: "roundRect",
          fillHex: "#1E3A8A",
          fillOpacity: 1,
          strokeHex: "#1E3A8A",
          strokeWidthPt: 0,
          strokeStyle: "none",
          cornerRadius: 0.1,
        },
        {
          x: 40,
          y: 156,
          w: 256,
          h: 270,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#2563EB",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        {
          x: 40,
          y: 476,
          w: 256,
          h: 274,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#0891B2",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        // Bottleneck
        {
          x: 354,
          y: 32,
          w: 300,
          h: 760,
          shape: "roundRect",
          fillHex: "#F4F0FC",
          fillOpacity: 0.78,
          strokeHex: "#7C3AED",
          strokeWidthPt: 1.5,
          strokeStyle: "lgDash",
          cornerRadius: 0.05,
        },
        {
          x: 374,
          y: 54,
          w: 260,
          h: 62,
          shape: "roundRect",
          fillHex: "#5B21B6",
          fillOpacity: 1,
          strokeHex: "#5B21B6",
          strokeWidthPt: 0,
          strokeStyle: "none",
          cornerRadius: 0.1,
        },
        {
          x: 376,
          y: 156,
          w: 256,
          h: 270,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#7C3AED",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        {
          x: 376,
          y: 476,
          w: 256,
          h: 274,
          shape: "roundRect",
          fillHex: "#EDE9FE",
          fillOpacity: 0.98,
          strokeHex: "#7C3AED",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        // Decoders
        {
          x: 690,
          y: 32,
          w: 292,
          h: 760,
          shape: "roundRect",
          fillHex: "#ECFDF5",
          fillOpacity: 0.78,
          strokeHex: "#0F766E",
          strokeWidthPt: 1.5,
          strokeStyle: "lgDash",
          cornerRadius: 0.05,
        },
        {
          x: 710,
          y: 54,
          w: 252,
          h: 62,
          shape: "roundRect",
          fillHex: "#0F766E",
          fillOpacity: 1,
          strokeHex: "#0F766E",
          strokeWidthPt: 0,
          strokeStyle: "none",
          cornerRadius: 0.1,
        },
        {
          x: 712,
          y: 156,
          w: 248,
          h: 270,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#0F766E",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        {
          x: 712,
          y: 476,
          w: 248,
          h: 274,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#D97706",
          strokeWidthPt: 1.4,
          strokeStyle: "solid",
          cornerRadius: 0.07,
        },
        // Objective Bar
        {
          x: 18,
          y: 834,
          w: 964,
          h: 126,
          shape: "roundRect",
          fillHex: "#FFFBEB",
          fillOpacity: 0.98,
          strokeHex: "#D97706",
          strokeWidthPt: 1.45,
          strokeStyle: "solid",
          cornerRadius: 0.08,
        },
      ],
      imagePatches: [],
      connectors: [
        {
          connectorType: "straight",
          points: [
            [296, 290],
            [376, 290],
          ],
          colorHex: "#2563EB",
          widthPt: 1.7,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "elbow",
          points: [
            [296, 612],
            [336, 612],
            [336, 340],
            [376, 340],
          ],
          colorHex: "#0891B2",
          widthPt: 1.7,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "straight",
          points: [
            [504, 426],
            [504, 476],
          ],
          colorHex: "#7C3AED",
          widthPt: 1.7,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "elbow",
          points: [
            [632, 612],
            [672, 612],
            [672, 290],
            [712, 290],
          ],
          colorHex: "#0F766E",
          widthPt: 1.7,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "straight",
          points: [
            [632, 612],
            [712, 612],
          ],
          colorHex: "#D97706",
          widthPt: 1.7,
          style: "solid",
          startArrow: "none",
          endArrow: "triangle",
        },
        {
          connectorType: "straight",
          points: [
            [836, 750],
            [836, 834],
          ],
          colorHex: "#D97706",
          widthPt: 1.6,
          style: "dash",
          startArrow: "none",
          endArrow: "triangle",
        },
      ],
      texts: [
        {
          text: "Dual-Stream Encoders",
          x: 46,
          y: 62,
          w: 244,
          h: 46,
          fontSizePt: 13.5,
          fontFamily: "sans",
          bold: true,
          italic: false,
          colorHex: "#FFFFFF",
          align: "center",
        },
        {
          text: "Multi-View Vision Swin-T\n2D Tokens F_vis ∈ ℝ^{N×C}",
          x: 54,
          y: 206,
          w: 228,
          h: 170,
          fontSizePt: 12.5,
          fontFamily: "sans",
          bold: true,
          italic: false,
          colorHex: "#1E3A8A",
          align: "center",
        },
        {
          text: "Sparse 3D Voxel Backbone\n3D Tokens F_geo ∈ ℝ^{M×C}",
          x: 54,
          y: 526,
          w: 228,
          h: 170,
          fontSizePt: 12.5,
          fontFamily: "sans",
          bold: true,
          italic: false,
          colorHex: "#155E75",
          align: "center",
        },
        {
          text: "Cross-Modal Fusion",
          x: 382,
          y: 62,
          w: 244,
          h: 46,
          fontSizePt: 13.5,
          fontFamily: "sans",
          bold: true,
          italic: false,
          colorHex: "#FFFFFF",
          align: "center",
        },
        {
          text: "Deformable 3D-2D Attention\nAttn(Q_geo, K_vis, V_vis)",
          x: 390,
          y: 206,
          w: 228,
          h: 170,
          fontSizePt: 12.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Uncertainty Gated Fusion\nZ = α ⊙ F_geo + (1 − α) ⊙ F_vis",
          x: 390,
          y: 526,
          w: 228,
          h: 170,
          fontSizePt: 12.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#3B0764",
          align: "center",
        },
        {
          text: "Task Decoders",
          x: 718,
          y: 62,
          w: 236,
          h: 46,
          fontSizePt: 13.5,
          fontFamily: "sans",
          bold: true,
          italic: false,
          colorHex: "#FFFFFF",
          align: "center",
        },
        {
          text: "3D Semantic Occupancy\nVoxel Field Ô ∈ [0,1]^{X×Y×Z}",
          x: 724,
          y: 206,
          w: 224,
          h: 170,
          fontSizePt: 12.5,
          fontFamily: "sans",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Kinematic Trajectory Head\nWaypoints τ̂_{1:T} & Risk Map",
          x: 724,
          y: 526,
          w: 224,
          h: 170,
          fontSizePt: 12.5,
          fontFamily: "sans",
          bold: true,
          italic: false,
          colorHex: "#0F172A",
          align: "center",
        },
        {
          text: "Joint Objective:   ℒ_total = ℒ_occ(Ô, O*) + λ₁ ℒ_traj(τ̂, τ*) + λ₂ ‖∇·v̂_phys‖₂²",
          x: 50,
          y: 856,
          w: 900,
          h: 82,
          fontSizePt: 13.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#78350F",
          align: "center",
        },
      ],
    },
  },
  results: {
    title: SAMPLE_PAPER_INPUTS.results.title,
    scene: {
      backgroundHex: "#FFFFFF",
      defaultFontFamily: "serif",
      containers: [
        {
          x: 24,
          y: 30,
          w: 952,
          h: 78,
          shape: "roundRect",
          fillHex: "#1E3A8A",
          fillOpacity: 1,
          strokeHex: "#1E3A8A",
          strokeWidthPt: 0,
          strokeStyle: "none",
          cornerRadius: 0.1,
        },
        ...RESULTS_CHART_1.containers,
        ...RESULTS_CHART_2.containers,
        ...RESULTS_CHART_3.containers,
        {
          x: 626,
          y: 562,
          w: 350,
          h: 396,
          shape: "roundRect",
          fillHex: "#ECF7F1",
          fillOpacity: 0.92,
          strokeHex: "#4E9F6D",
          strokeWidthPt: 1.5,
          strokeStyle: "lgDash",
          cornerRadius: 0.06,
        },
        {
          x: 650,
          y: 590,
          w: 302,
          h: 60,
          shape: "roundRect",
          fillHex: "#2F7D53",
          fillOpacity: 1,
          strokeHex: "#2F7D53",
          strokeWidthPt: 0,
          strokeStyle: "none",
          cornerRadius: 0.1,
        },
        {
          x: 650,
          y: 678,
          w: 302,
          h: 112,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#4E9F6D",
          strokeWidthPt: 1.3,
          strokeStyle: "solid",
          cornerRadius: 0.08,
        },
        {
          x: 650,
          y: 814,
          w: 302,
          h: 116,
          shape: "roundRect",
          fillHex: "#FFFFFF",
          fillOpacity: 0.98,
          strokeHex: "#3B6FB6",
          strokeWidthPt: 1.3,
          strokeStyle: "solid",
          cornerRadius: 0.08,
        },
      ],
      imagePatches: [],
      connectors: [
        ...RESULTS_CHART_1.connectors,
        ...RESULTS_CHART_2.connectors,
        ...RESULTS_CHART_3.connectors,
      ],
      texts: [
        {
          text: "Empirical Evaluation: Rollout Consistency, Horizon Scaling & Component Ablation",
          x: 48,
          y: 44,
          w: 904,
          h: 50,
          fontSizePt: 14,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#FFFFFF",
          align: "center",
        },
        ...RESULTS_CHART_1.texts,
        ...RESULTS_CHART_2.texts,
        ...RESULTS_CHART_3.texts,
        {
          text: "(d) Key Takeaways",
          x: 660,
          y: 598,
          w: 282,
          h: 44,
          fontSizePt: 13,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#FFFFFF",
          align: "center",
        },
        {
          text: "2.0×10⁻⁴ Residual\n99.8% Drift Elimination",
          x: 662,
          y: 692,
          w: 278,
          h: 84,
          fontSizePt: 12.5,
          fontFamily: "math",
          bold: true,
          italic: false,
          colorHex: "#14532D",
          align: "center",
        },
        {
          text: "Zero Extra Parameters\nDepth Branch Preserved",
          x: 662,
          y: 828,
          w: 278,
          h: 88,
          fontSizePt: 12.5,
          fontFamily: "serif",
          bold: true,
          italic: false,
          colorHex: "#1E3A8A",
          align: "center",
        },
      ],
    },
  },
};
