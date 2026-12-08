import type { FigureItem } from "./types";
import {
  getOrReconstructScene,
  resolveFontFace,
  safeSlug,
  type PreparedReconstruction,
  type VlmClientConfig,
} from "./scene-reconstruct";

export {
  DEFAULT_VLM_CONFIG,
  loadSavedVlmConfig,
  saveVlmConfig,
  type VlmClientConfig,
} from "./scene-reconstruct";

function stripHash(hex: string, fallback = "334155"): string {
  const s = (hex || "").trim().replace(/^#/, "");
  return /^[0-9A-Fa-f]{6}$/.test(s) ? s.toUpperCase() : fallback;
}

function mapPptDash(
  style: "solid" | "dash" | "lgDash" | "dot"
): "solid" | "dash" | "lgDash" | "sysDot" {
  if (style === "lgDash") return "lgDash";
  if (style === "dash") return "dash";
  if (style === "dot") return "sysDot";
  return "solid";
}

function mapPptArrow(kind: "none" | "triangle" | "open"): "none" | "triangle" | "arrow" {
  if (kind === "triangle") return "triangle";
  if (kind === "open") return "arrow";
  return "none";
}

export interface PptxSkillExportResult {
  fileName: string;
  elementCount: number;
  skill: "scientific-illustrator" | "pptxgenjs-fallback";
  report?: Record<string, unknown>;
}

function triggerBase64Download(
  base64: string,
  mimeType: string,
  fileName: string
): void {
  const bin = atob(base64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  const blob = new Blob([bytes], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

/**
 * 1:1 Replica Editable PowerPoint (.pptx) Exporter
 * Primary engine: `scientific-illustrator` skill (Designer -> OOXML Drawer with native
 * <a:stCxn>/<a:endCxn> connectors -> Reviewer audit -> Corrector repair -> Re-Audit).
 * Automatic fallback: client-side PptxGenJS if backend Python skill is unavailable.
 */
export async function exportPreparedSceneToPptx(
  prep: PreparedReconstruction,
  docTitle: string,
  fileNameStem: string,
  signal?: AbortSignal
): Promise<PptxSkillExportResult> {
  const { scene, fullImageDataUrl, patchDataUrls, slideW, slideH } = prep;
  const elementCount =
    scene.containers.length +
    scene.imagePatches.length +
    scene.connectors.length +
    scene.texts.length;

  // 1. Primary path: invoke deployed `scientific-illustrator` skill API
  try {
    const res = await fetch("/api/skill-ppt", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal,
      body: JSON.stringify({
        title: docTitle,
        fileNameStem,
        scene,
        slideW,
        slideH,
        fullImageDataUrl,
        patchDataUrls,
      }),
    });
    if (res.ok) {
      const data = (await res.json()) as {
        pptxBase64?: string;
        fileName?: string;
        report?: Record<string, unknown>;
      };
      if (data.pptxBase64) {
        const fileName = data.fileName || `${fileNameStem}.pptx`;
        triggerBase64Download(
          data.pptxBase64,
          "application/vnd.openxmlformats-officedocument.presentationml.presentation",
          fileName
        );
        const reportedShapes = Number(data.report?.shapeCount || 0);
        return {
          fileName,
          elementCount: reportedShapes > 0 ? reportedShapes : elementCount,
          skill: "scientific-illustrator",
          report: data.report,
        };
      }
    }
  } catch (err) {
    if (err instanceof Error && err.name === "AbortError") throw err;
    // Fall through to client-side PptxGenJS fallback
  }

  // 2. Fallback path: pure browser PptxGenJS
  const PptxGenJS = (await import("pptxgenjs")).default;
  const pptx = new PptxGenJS();

  pptx.defineLayout({ name: "SCIFIG_CUSTOM", width: slideW, height: slideH });
  pptx.layout = "SCIFIG_CUSTOM";
  pptx.author = "SciFig AI Studio";
  pptx.title = docTitle;

  const padX = 0.28;
  const padY = 0.24;
  const drawW = slideW - padX * 2;
  const drawH = slideH - padY * 2;

  const toX = (nx: number) => padX + (nx / 1000) * drawW;
  const toY = (ny: number) => padY + (ny / 1000) * drawH;
  const toW = (nw: number) => Math.max(0.05, (nw / 1000) * drawW);
  const toH = (nh: number) => Math.max(0.05, (nh / 1000) * drawH);

  // ==================== SLIDE 1: 1:1 Editable Vector Diagram ====================
  const s1 = pptx.addSlide();
  s1.background = { color: stripHash(scene.backgroundHex, "FFFFFF") };

  // 1. Containers (sorted largest-area first so mother frames stay behind inner cards)
  const sortedContainers = [...scene.containers].sort(
    (a, b) => b.w * b.h - a.w * a.h
  );
  for (const c of sortedContainers) {
    const useRect = c.shape === "rect" || (c.cornerRadius !== undefined && c.cornerRadius <= 0.01);
    const shapeType =
      c.shape === "ellipse"
        ? pptx.ShapeType.ellipse
        : useRect
          ? pptx.ShapeType.rect
          : pptx.ShapeType.roundRect;

    const transparency = Math.round((1 - c.fillOpacity) * 100);
    s1.addShape(shapeType, {
      x: toX(c.x),
      y: toY(c.y),
      w: toW(c.w),
      h: toH(c.h),
      rectRadius: !useRect && c.shape === "roundRect" ? (c.cornerRadius || 0.07) : undefined,
      fill:
        c.fillOpacity <= 0.02
          ? { color: "FFFFFF", transparency: 100 }
          : {
              color: stripHash(c.fillHex, "F8FAFC"),
              transparency: Math.max(0, Math.min(96, transparency)),
            },
      line:
        c.strokeStyle === "none" || c.strokeWidthPt <= 0
          ? { color: stripHash(c.fillHex, "FFFFFF"), width: 0, transparency: 100 }
          : {
              color: stripHash(c.strokeHex, "1E293B"),
              width: c.strokeWidthPt,
              dashType: mapPptDash(c.strokeStyle),
            },
    });
  }

  // 2. Cropped raster patches (photos / icons / heatmaps)
  scene.imagePatches.forEach((p, idx) => {
    const patchPng = patchDataUrls[idx];
    if (patchPng) {
      s1.addImage({
        data: patchPng,
        x: toX(p.x),
        y: toY(p.y),
        w: toW(p.w),
        h: toH(p.h),
      });
    }
  });

  // 3. High-precision Connectors (2D Block Arrows, Curly/Square Brackets, & Orthogonal Polylines)
  for (const ln of scene.connectors) {
    if (ln.connectorType === "blockArrow") {
      const dir = ln.direction;
      const arrowShape =
        dir === "left"
          ? pptx.ShapeType.leftArrow
          : dir === "down"
            ? pptx.ShapeType.downArrow
            : dir === "up"
              ? pptx.ShapeType.upArrow
              : pptx.ShapeType.rightArrow;
      const fHex = stripHash(ln.fillHex || ln.colorHex, "CBD5E1");
      const sHex = stripHash(ln.colorHex, fHex);
      s1.addShape(arrowShape, {
        x: toX(ln.x ?? 0),
        y: toY(ln.y ?? 0),
        w: toW(ln.w ?? 40),
        h: toH(ln.h ?? 36),
        fill: { color: fHex },
        line:
          ln.widthPt > 0
            ? { color: sHex, width: ln.widthPt }
            : { color: fHex, width: 0, transparency: 100 },
      });
    } else if (ln.connectorType === "bracket") {
      const dir = ln.direction;
      const brShape =
        dir === "rightBrace"
          ? pptx.ShapeType.rightBrace
          : dir === "leftBracket"
            ? pptx.ShapeType.leftBracket
            : dir === "rightBracket"
              ? pptx.ShapeType.rightBracket
              : pptx.ShapeType.leftBrace;
      s1.addShape(brShape, {
        x: toX(ln.x ?? 0),
        y: toY(ln.y ?? 0),
        w: Math.max(0.12, toW(ln.w ?? 20)),
        h: Math.max(0.2, toH(ln.h ?? 80)),
        line: {
          color: stripHash(ln.colorHex, "475569"),
          width: ln.widthPt || 1.25,
          dashType: mapPptDash(ln.style),
        },
      });
    } else if (ln.points && ln.points.length >= 2) {
      const segCount = ln.points.length - 1;
      for (let i = 0; i < segCount; i++) {
        const [nx1, ny1] = ln.points[i];
        const [nx2, ny2] = ln.points[i + 1];
        const x1 = toX(nx1);
        const y1 = toY(ny1);
        const x2 = toX(nx2);
        const y2 = toY(ny2);
        s1.addShape(pptx.ShapeType.line, {
          x: Math.min(x1, x2),
          y: Math.min(y1, y2),
          w: Math.max(0.001, Math.abs(x2 - x1)),
          h: Math.max(0.001, Math.abs(y2 - y1)),
          flipH: x2 < x1,
          flipV: y2 < y1,
          line: {
            color: stripHash(ln.colorHex, "1E293B"),
            width: ln.widthPt,
            dashType: mapPptDash(ln.style),
            beginArrowType: i === 0 ? mapPptArrow(ln.startArrow) : "none",
            endArrowType: i === segCount - 1 ? mapPptArrow(ln.endArrow) : "none",
          },
        });
      }
    }
  }

  // 4. Independent Editable Texts with True Font Family, Bold/Italic & Calibrated Point Size
  for (const t of scene.texts) {
    s1.addText(t.text, {
      x: toX(t.x),
      y: toY(t.y),
      w: Math.max(0.25, toW(t.w) * 1.05),
      h: Math.max(0.18, toH(t.h) * 1.08),
      fontFace: resolveFontFace(t.fontFamily),
      fontSize: t.fontSizePt,
      color: stripHash(t.colorHex, "0F172A"),
      bold: t.bold,
      italic: t.italic,
      align: t.align,
      valign: "middle",
      margin: 0,
    });
  }

  // ==================== SLIDE 2: Reference Snapshot ====================
  if (fullImageDataUrl) {
    const s2 = pptx.addSlide();
    s2.background = { color: "F8FAFC" };
    s2.addImage({
      data: fullImageDataUrl,
      x: padX,
      y: padY,
      w: drawW,
      h: drawH,
    });
  }

  const fileName = `${fileNameStem}.pptx`;
  await pptx.writeFile({ fileName });
  return { fileName, elementCount, skill: "pptxgenjs-fallback" };
}

export async function exportAiReconstructedPptx(
  item: FigureItem,
  config: VlmClientConfig,
  opts?: { signal?: AbortSignal; onStage?: (stage: "reconstruct" | "render") => void }
): Promise<PptxSkillExportResult> {
  opts?.onStage?.("reconstruct");
  const prep = await getOrReconstructScene(item, config, opts?.signal);
  opts?.onStage?.("render");
  const stem = `SciFig_${safeSlug(item.venue)}_${item.venue_year}_${safeSlug(
    item.id.slice(0, 8)
  )}_1to1`;
  return await exportPreparedSceneToPptx(
    prep,
    `${item.venue} ${item.venue_year} - 1:1 Editable PPTX`,
    stem,
    opts?.signal
  );
}
