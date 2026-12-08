import type {
  FontFamilyKind,
  ReconstructedConnector,
  ReconstructedContainer,
  ReconstructedText,
} from "@/app/api/pptx-reconstruct/route";

export interface ScientificChartSeries {
  name: string;
  values: number[];
  colorHex?: string;
  style?: "solid" | "dash";
}

export interface ScientificChartSpec {
  x: number;
  y: number;
  w: number;
  h: number;
  chartType: "bar" | "groupedBar" | "line" | "horizBar";
  title: string;
  categories: string[];
  series: ScientificChartSeries[];
  yLabel?: string;
  badgeText?: string;
}

function clamp(v: number, lo: number, hi: number): number {
  if (!Number.isFinite(v)) return lo;
  return Math.max(lo, Math.min(hi, v));
}

function normHex(h: string | undefined, fallback: string): string {
  if (!h) return fallback;
  const s = h.trim().replace(/^#/, "");
  return /^[0-9A-Fa-f]{6}$/.test(s) ? `#${s.toUpperCase()}` : fallback;
}

function tintWithWhite(hex: string, whiteRatio = 0.86): string {
  const s = normHex(hex, "#3B6FB6").slice(1);
  const r = parseInt(s.slice(0, 2), 16);
  const g = parseInt(s.slice(2, 4), 16);
  const b = parseInt(s.slice(4, 6), 16);
  const mix = (c: number) =>
    Math.round(255 * whiteRatio + c * (1 - whiteRatio))
      .toString(16)
      .padStart(2, "0");
  return `#${mix(r)}${mix(g)}${mix(b)}`.toUpperCase();
}

export function formatChartValue(v: number): string {
  if (!Number.isFinite(v)) return "0";
  const abs = Math.abs(v);
  if (abs === 0) return "0";
  if (abs > 0 && abs < 0.005) {
    return v.toExponential(1).replace("e+", "e");
  }
  if (abs < 1) {
    return Number(v.toFixed(3)).toString();
  }
  if (abs < 10) {
    return Number(v.toFixed(2)).toString();
  }
  if (abs < 100) {
    return Number(v.toFixed(1)).toString();
  }
  return Math.round(v).toString();
}

/**
 * Deterministically compiles high-level ScientificChartSpec plots (line curves, grouped bar charts,
 * horizontal ablation bars) into 100% native editable vector containers, polylines, markers, and labels
 * so they render crisply in browser SVG, Microsoft Visio (.vsdx), and PowerPoint (.pptx),
 * and automatically respond to 0ms live academic palette re-theming.
 */
export function compileChartToPrimitives(
  chart: ScientificChartSpec,
  paletteHexes: string[],
  fontFamily: FontFamilyKind = "serif"
): {
  containers: ReconstructedContainer[];
  connectors: ReconstructedConnector[];
  texts: ReconstructedText[];
} {
  const containers: ReconstructedContainer[] = [];
  const connectors: ReconstructedConnector[] = [];
  const texts: ReconstructedText[] = [];

  const x = clamp(Math.round(chart.x), 12, 940);
  const y = clamp(Math.round(chart.y), 12, 920);
  const w = clamp(Math.round(chart.w), 180, 1000 - x - 10);
  const h = clamp(Math.round(chart.h), 170, 1000 - y - 10);

  const pal =
    paletteHexes.length >= 3
      ? paletteHexes.map((c) => normHex(c, "#3B6FB6"))
      : ["#3B6FB6", "#D97742", "#4E9F6D", "#7A68AE", "#52A8C4"];

  const primaryAccent = pal[0];
  const cats = (chart.categories || []).slice(0, 6).map((c) => String(c).slice(0, 16));
  const rawSeries = (chart.series || []).slice(0, 3);
  if (cats.length === 0 || rawSeries.length === 0) {
    return { containers, connectors, texts };
  }

  // Normalize series colors so baseline vs proposed have strong visual contrast
  const series = rawSeries.map((s, idx) => {
    const defaultColor =
      rawSeries.length === 2 && idx === 0
        ? pal[1] // Warm/contrast color for baseline
        : rawSeries.length === 2 && idx === 1
          ? pal[2] || pal[0] // Rich emerald/primary for Ours
          : pal[idx % pal.length];
    return {
      name: String(s.name || `Series ${idx + 1}`).slice(0, 22),
      values: cats.map((_, ci) => {
        const val = Number(s.values?.[ci] ?? s.values?.[0] ?? 0);
        return Number.isFinite(val) ? val : 0;
      }),
      colorHex: normHex(s.colorHex, defaultColor),
      style: s.style === "dash" ? ("dash" as const) : ("solid" as const),
    };
  });

  // 1. Outer Crisp Chart Frame Card
  containers.push({
    x,
    y,
    w,
    h,
    shape: "roundRect",
    cornerRadius: 0.05,
    fillHex: "#FFFFFF",
    fillOpacity: 0.98,
    strokeHex: primaryAccent,
    strokeStyle: "solid",
    strokeWidthPt: 1.35,
  });

  // Top subtle header strip inside chart card
  const headerH = Math.min(54, Math.max(40, Math.round(h * 0.13)));
  containers.push({
    x: x + 6,
    y: y + 6,
    w: w - 12,
    h: headerH,
    shape: "roundRect",
    cornerRadius: 0.08,
    fillHex: tintWithWhite(primaryAccent, 0.88),
    fillOpacity: 1,
    strokeHex: primaryAccent,
    strokeStyle: "none",
    strokeWidthPt: 0,
  });

  const hasBadge = Boolean(chart.badgeText && chart.badgeText.trim());
  const badgeW = hasBadge ? Math.min(Math.round(w * 0.36), 135) : 0;

  texts.push({
    x: x + 16,
    y: y + 10,
    w: w - 32 - (hasBadge ? badgeW + 8 : 0),
    h: headerH - 8,
    text: String(chart.title || "Quantitative Comparison").slice(0, 46),
    fontFamily,
    fontSizePt: 11.5,
    colorHex: "#0F172A",
    bold: true,
    italic: false,
    align: hasBadge ? "left" : "center",
  });

  if (hasBadge && chart.badgeText) {
    const badgeColor = pal[2] || pal[0];
    containers.push({
      x: x + w - badgeW - 14,
      y: y + 12,
      w: badgeW,
      h: headerH - 12,
      shape: "roundRect",
      cornerRadius: 0.18,
      fillHex: badgeColor,
      fillOpacity: 1,
      strokeHex: badgeColor,
      strokeStyle: "none",
      strokeWidthPt: 0,
    });
    texts.push({
      x: x + w - badgeW - 10,
      y: y + 14,
      w: badgeW - 8,
      h: headerH - 16,
      text: chart.badgeText.trim().slice(0, 20),
      fontFamily,
      fontSizePt: 10,
      colorHex: "#FFFFFF",
      bold: true,
      italic: false,
      align: "center",
    });
  }

  // 2. Legend Row (when >= 2 series)
  const showLegend = series.length >= 2;
  const legendTop = y + headerH + 12;
  const legendH = showLegend ? 32 : 0;

  if (showLegend) {
    const slotW = Math.floor((w - 32) / series.length);
    series.forEach((s, idx) => {
      const lx = x + 18 + idx * slotW;
      if (chart.chartType === "line") {
        connectors.push({
          connectorType: "straight",
          points: [
            [lx + 4, legendTop + 15],
            [lx + 26, legendTop + 15],
          ],
          colorHex: s.colorHex,
          style: s.style,
          widthPt: 2.0,
          startArrow: "none",
          endArrow: "none",
        });
        containers.push({
          x: lx + 11,
          y: legendTop + 9,
          w: 8,
          h: 12,
          shape: "ellipse",
          fillHex: s.colorHex,
          fillOpacity: 1,
          strokeHex: "#FFFFFF",
          strokeStyle: "solid",
          strokeWidthPt: 0.8,
        });
      } else {
        containers.push({
          x: lx + 4,
          y: legendTop + 8,
          w: 16,
          h: 15,
          shape: "roundRect",
          cornerRadius: 0.15,
          fillHex: s.colorHex,
          fillOpacity: 0.92,
          strokeHex: s.colorHex,
          strokeStyle: "solid",
          strokeWidthPt: 0.8,
        });
      }
      texts.push({
        x: lx + 28,
        y: legendTop + 2,
        w: Math.max(40, slotW - 32),
        h: 26,
        text: s.name,
        fontFamily,
        fontSizePt: 10,
        colorHex: "#1E293B",
        bold: true,
        italic: false,
        align: "left",
      });
    });
  }

  const allVals = series.flatMap((s) => s.values);
  const rawMax = Math.max(0.0001, ...allVals);
  const rawMin = Math.min(0, ...allVals);
  const yMax = rawMax * 1.18;
  const span = Math.max(0.0001, yMax - rawMin);

  // ==================== HORIZONTAL BAR CHART ====================
  if (chart.chartType === "horizBar") {
    const plotLeft = x + Math.min(115, Math.max(76, Math.round(w * 0.28)));
    const plotRight = x + w - 52;
    const plotTop = legendTop + legendH + 10;
    const plotBot = y + h - 24;
    const plotW = Math.max(60, plotRight - plotLeft);
    const plotH = Math.max(60, plotBot - plotTop);

    // Y spine
    connectors.push({
      connectorType: "straight",
      points: [
        [plotLeft, plotTop],
        [plotLeft, plotBot],
      ],
      colorHex: "#475569",
      style: "solid",
      widthPt: 1.2,
      startArrow: "none",
      endArrow: "none",
    });

    const rowStep = plotH / cats.length;
    const s0 = series[0];
    cats.forEach((cat, ci) => {
      const val = Math.max(0, s0.values[ci] ?? 0);
      const ratio = val > 0 ? Math.max(0.07, val / yMax) : 0.02;
      const bw = Math.max(8, Math.round(plotW * Math.min(1, ratio)));
      const bh = Math.min(42, Math.max(16, Math.round(rowStep * 0.56)));
      const by = Math.round(plotTop + ci * rowStep + (rowStep - bh) / 2);
      const barColor =
        ci === cats.length - 1 ? pal[2] || pal[0] : pal[ci % pal.length];

      // Category label on left
      texts.push({
        x: x + 12,
        y: by - 2,
        w: plotLeft - x - 18,
        h: bh + 4,
        text: cat,
        fontFamily,
        fontSizePt: 10.5,
        colorHex: "#1E293B",
        bold: ci === cats.length - 1,
        italic: false,
        align: "right",
      });

      // Bar
      containers.push({
        x: plotLeft + 2,
        y: by,
        w: bw,
        h: bh,
        shape: "roundRect",
        cornerRadius: 0.12,
        fillHex: barColor,
        fillOpacity: 0.9,
        strokeHex: barColor,
        strokeStyle: "solid",
        strokeWidthPt: 1,
      });

      // Value label on right of bar
      texts.push({
        x: plotLeft + bw + 6,
        y: by - 2,
        w: 44,
        h: bh + 4,
        text: formatChartValue(val),
        fontFamily: "math",
        fontSizePt: 10,
        colorHex: "#0F172A",
        bold: true,
        italic: false,
        align: "left",
      });
    });

    return { containers, connectors, texts };
  }

  // ==================== VERTICAL AXES SETUP (BAR / GROUPED BAR / LINE) ====================
  const plotLeft = x + 56;
  const plotRight = x + w - 20;
  const plotTop = legendTop + legendH + 14;
  const plotBot = y + h - 46;
  const plotW = Math.max(80, plotRight - plotLeft);
  const plotH = Math.max(70, plotBot - plotTop);

  // 3 subtle horizontal reference gridlines + Y tick labels
  for (let gi = 0; gi <= 2; gi++) {
    const frac = gi / 2; // 0 (bottom), 0.5 (mid), 1.0 (top)
    const gy = Math.round(plotBot - frac * plotH);
    const tickVal = rawMin + frac * span;

    if (gi > 0) {
      connectors.push({
        connectorType: "straight",
        points: [
          [plotLeft, gy],
          [plotRight, gy],
        ],
        colorHex: "#CBD5E1",
        style: "dot",
        widthPt: 0.85,
        startArrow: "none",
        endArrow: "none",
      });
    }

    texts.push({
      x: x + 8,
      y: gy - 13,
      w: plotLeft - x - 12,
      h: 26,
      text: formatChartValue(tickVal),
      fontFamily: "math",
      fontSizePt: 9.5,
      colorHex: "#475569",
      bold: false,
      italic: false,
      align: "right",
    });
  }

  // Crisp Y-axis & X-axis lines
  connectors.push({
    connectorType: "straight",
    points: [
      [plotLeft, plotTop - 6],
      [plotLeft, plotBot],
    ],
    colorHex: "#334155",
    style: "solid",
    widthPt: 1.25,
    startArrow: "none",
    endArrow: "none",
  });
  connectors.push({
    connectorType: "straight",
    points: [
      [plotLeft, plotBot],
      [plotRight + 4, plotBot],
    ],
    colorHex: "#334155",
    style: "solid",
    widthPt: 1.25,
    startArrow: "none",
    endArrow: "none",
  });

  const groupStep = plotW / cats.length;

  // X-axis category labels
  cats.forEach((cat, ci) => {
    const cx = Math.round(plotLeft + (ci + 0.5) * groupStep);
    const lw = Math.max(36, Math.round(groupStep * 0.94));
    texts.push({
      x: Math.round(cx - lw / 2),
      y: plotBot + 6,
      w: lw,
      h: 32,
      text: cat,
      fontFamily,
      fontSizePt: 10.5,
      colorHex: "#1E293B",
      bold: true,
      italic: false,
      align: "center",
    });
  });

  if (chart.chartType === "line") {
    // ==================== MULTI-SERIES LINE CURVES + DATA MARKERS ====================
    series.forEach((s, si) => {
      const pts: [number, number][] = cats.map((_, ci) => {
        const cx =
          cats.length === 1
            ? Math.round(plotLeft + plotW / 2)
            : Math.round(
                plotLeft +
                  groupStep * 0.35 +
                  (ci / (cats.length - 1)) * (plotW - groupStep * 0.7)
              );
        const norm = clamp((s.values[ci] - rawMin) / span, 0.03, 0.96);
        const cy = Math.round(plotBot - norm * plotH);
        return [cx, cy];
      });

      if (pts.length >= 2) {
        connectors.push({
          connectorType: "straight",
          points: pts,
          colorHex: s.colorHex,
          style: s.style || (si === 0 && series.length > 1 ? "dash" : "solid"),
          widthPt: si === series.length - 1 ? 2.2 : 1.8,
          startArrow: "none",
          endArrow: "none",
        });
      }

      // Circular data markers (aspect-corrected 10x17 in 1000x1000 for 16:9 canvas)
      pts.forEach(([px, py], ci) => {
        containers.push({
          x: px - 5,
          y: py - 8,
          w: 10,
          h: 16,
          shape: "ellipse",
          fillHex: s.colorHex,
          fillOpacity: 1,
          strokeHex: "#FFFFFF",
          strokeStyle: "solid",
          strokeWidthPt: 1.0,
        });

        // Show clean endpoint value label on final horizon point
        if (ci === pts.length - 1) {
          texts.push({
            x: px - 28,
            y: Math.max(plotTop - 8, py - 30),
            w: 56,
            h: 22,
            text: formatChartValue(s.values[ci]),
            fontFamily: "math",
            fontSizePt: 9.5,
            colorHex: s.colorHex,
            bold: true,
            italic: false,
            align: "center",
          });
        }
      });
    });
  } else {
    // ==================== SINGLE OR GROUPED VERTICAL BAR CHART ====================
    const groupUsableW = groupStep * 0.68;
    const barGap = series.length > 1 ? 4 : 0;
    const singleBarW = clamp(
      Math.floor((groupUsableW - barGap * (series.length - 1)) / series.length),
      12,
      56
    );
    const totalClusterW =
      singleBarW * series.length + barGap * (series.length - 1);

    cats.forEach((_, ci) => {
      const clusterStartX = Math.round(
        plotLeft + (ci + 0.5) * groupStep - totalClusterW / 2
      );
      series.forEach((s, si) => {
        const val = Math.max(0, s.values[ci] ?? 0);
        // Preserve visible floor (6%) for tiny non-zero residuals like 2.0e-4 vs 0.108
        const norm = val > 0 ? clamp((val - rawMin) / span, 0.065, 0.94) : 0.02;
        const bh = Math.max(8, Math.round(norm * plotH));
        const bx = clusterStartX + si * (singleBarW + barGap);
        const by = plotBot - bh;

        const barColor =
          series.length === 1
            ? ci === cats.length - 1
              ? pal[2] || pal[0]
              : pal[ci % pal.length]
            : s.colorHex;

        containers.push({
          x: bx,
          y: by,
          w: singleBarW,
          h: bh,
          shape: "roundRect",
          cornerRadius: 0.08,
          fillHex: barColor,
          fillOpacity: 0.92,
          strokeHex: barColor,
          strokeStyle: "solid",
          strokeWidthPt: 1,
        });

        // Value callout above bar (when bars aren't ultra-crowded)
        if (singleBarW >= 18 || series.length <= 2) {
          const valW = Math.max(singleBarW + 16, 38);
          texts.push({
            x: Math.round(bx + singleBarW / 2 - valW / 2),
            y: Math.max(plotTop - 12, by - 25),
            w: valW,
            h: 22,
            text: formatChartValue(val),
            fontFamily: "math",
            fontSizePt: 9.5,
            colorHex: "#0F172A",
            bold: true,
            italic: false,
            align: "center",
          });
        }
      });
    });
  }

  return { containers, connectors, texts };
}
