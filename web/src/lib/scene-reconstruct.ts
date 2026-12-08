import type { FigureItem } from "./types";
import type {
  FontFamilyKind,
  ReconstructedScene,
} from "@/app/api/pptx-reconstruct/route";

export interface VlmClientConfig {
  provider: "openai_compatible" | "gemini";
  baseUrl: string;
  apiKey: string;
  model: string;
}

const CONFIG_STORAGE_KEY = "scifig_vlm_pptx_config_v1";

export const DEFAULT_VLM_CONFIG: VlmClientConfig = {
  provider: "openai_compatible",
  baseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1",
  apiKey: "",
  model: "qwen-vl-max-latest",
};

export function loadSavedVlmConfig(): VlmClientConfig {
  if (typeof window === "undefined") return DEFAULT_VLM_CONFIG;
  try {
    const raw = window.localStorage.getItem(CONFIG_STORAGE_KEY);
    if (!raw) return DEFAULT_VLM_CONFIG;
    const parsed = JSON.parse(raw) as Partial<VlmClientConfig>;
    return {
      provider: parsed.provider === "gemini" ? "gemini" : "openai_compatible",
      baseUrl: parsed.baseUrl ?? DEFAULT_VLM_CONFIG.baseUrl,
      apiKey: parsed.apiKey ?? "",
      model: parsed.model ?? DEFAULT_VLM_CONFIG.model,
    };
  } catch {
    return DEFAULT_VLM_CONFIG;
  }
}

export function saveVlmConfig(cfg: VlmClientConfig): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(CONFIG_STORAGE_KEY, JSON.stringify(cfg));
  } catch {
    // ignore storage quota errors
  }
}

export function resolveFontFace(kind: FontFamilyKind): string {
  switch (kind) {
    case "serif":
      return "Times New Roman";
    case "math":
      return "Cambria";
    case "mono":
      return "Consolas";
    case "cjk":
      return "Microsoft YaHei";
    case "sans":
    default:
      return "Arial";
  }
}

export function safeSlug(text: string): string {
  return (
    text
      .replace(/[^a-zA-Z0-9\u4e00-\u9fa5_-]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 42) || "figure"
  );
}

export interface PreparedReconstruction {
  scene: ReconstructedScene;
  canvasW: number;
  canvasH: number;
  fullImageDataUrl: string;
  patchDataUrls: (string | null)[];
  slideW: number;
  slideH: number;
}

// Session cache so exporting both Visio (.vsdx) and PPT (.pptx) on the same figure reuses 1 VLM call!
const sceneCache = new Map<string, PreparedReconstruction>();

async function loadFigureToHiResCanvas(src: string): Promise<HTMLCanvasElement> {
  return await new Promise<HTMLCanvasElement>((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      const natW = img.naturalWidth || img.width;
      const natH = img.naturalHeight || img.height;
      // Keep crisp resolution up to 1600px on longest side for sharp font & line recognition
      const scale = Math.min(1, 1600 / Math.max(natW, natH));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(natW * scale));
      canvas.height = Math.max(1, Math.round(natH * scale));
      const ctx = canvas.getContext("2d", { willReadFrequently: true });
      if (!ctx) {
        reject(new Error("Canvas 2D context unavailable"));
        return;
      }
      ctx.fillStyle = "#FFFFFF";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      resolve(canvas);
    };
    img.onerror = () => reject(new Error("无法加载原图进行 1:1 视觉拆解"));
    img.src = src;
  });
}

function rgbToHex(r: number, g: number, b: number): string {
  const c = (v: number) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0");
  return `#${c(r)}${c(g)}${c(b)}`.toUpperCase();
}

function hexToRgb(hex: string): [number, number, number] {
  const s = hex.replace(/^#/, "");
  if (s.length !== 6) return [30, 41, 59];
  return [
    parseInt(s.slice(0, 2), 16),
    parseInt(s.slice(2, 4), 16),
    parseInt(s.slice(4, 6), 16),
  ];
}

function colorDist(a: [number, number, number], b: [number, number, number]): number {
  return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
}

/**
 * Pixel-level color & typography calibrator:
 * - Refines container fillHex from actual interior canvas pixels (eliminating LLM color guessing!)
 * - Refines text colorHex by sampling highest-contrast foreground ink pixels inside each text box
 * - Calibrates fontSizePt from exact physical bounding-box height & width so text never overflows or shrinks
 */
function calibrateSceneFromPixels(
  scene: ReconstructedScene,
  canvas: HTMLCanvasElement,
  drawW: number,
  drawH: number
): ReconstructedScene {
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return scene;

  const W = canvas.width;
  const H = canvas.height;
  const imgData = ctx.getImageData(0, 0, W, H).data;

  const getPixel = (px: number, py: number): [number, number, number] => {
    const cx = Math.max(0, Math.min(W - 1, Math.round(px)));
    const cy = Math.max(0, Math.min(H - 1, Math.round(py)));
    const idx = (cy * W + cx) * 4;
    return [imgData[idx], imgData[idx + 1], imgData[idx + 2]];
  };

  // 1. Calibrate container fill colors from dominant non-stroke interior pixels
  const calibratedContainers = scene.containers.map((c) => {
    if (c.fillOpacity <= 0.08) return c;
    const x0 = (c.x / 1000) * W;
    const y0 = (c.y / 1000) * H;
    const cw = (c.w / 1000) * W;
    const ch = (c.h / 1000) * H;
    if (cw < 12 || ch < 12) return c;

    // Sample a 9x9 interior grid avoiding outer 12% border
    const samples: [number, number, number][] = [];
    for (let gy = 1; gy <= 9; gy++) {
      for (let gx = 1; gx <= 9; gx++) {
        const sx = x0 + cw * (0.12 + 0.76 * (gx / 10));
        const sy = y0 + ch * (0.12 + 0.76 * (gy / 10));
        samples.push(getPixel(sx, sy));
      }
    }

    // Group samples by quantized color bin (step 12) to pick background mode rather than text strokes
    const bins = new Map<string, { sum: [number, number, number]; count: number }>();
    for (const [r, g, b] of samples) {
      const key = `${Math.round(r / 12)},${Math.round(g / 12)},${Math.round(b / 12)}`;
      const prev = bins.get(key);
      if (prev) {
        prev.sum[0] += r;
        prev.sum[1] += g;
        prev.sum[2] += b;
        prev.count += 1;
      } else {
        bins.set(key, { sum: [r, g, b], count: 1 });
      }
    }
    let bestBin: { sum: [number, number, number]; count: number } | null = null;
    for (const b of bins.values()) {
      if (!bestBin || b.count > bestBin.count) bestBin = b;
    }

    let nextFill = c.fillHex;
    if (bestBin && bestBin.count >= Math.floor(samples.length * 0.28)) {
      const mr = bestBin.sum[0] / bestBin.count;
      const mg = bestBin.sum[1] / bestBin.count;
      const mb = bestBin.sum[2] / bestBin.count;
      const vlmRgb = hexToRgb(c.fillHex);
      // Use exact pixel background unless VLM picked an intentional color on a sparse container
      if (colorDist([mr, mg, mb], vlmRgb) < 110 || c.w * c.h < 180_000) {
        nextFill = rgbToHex(mr, mg, mb);
      }
    }
    return { ...c, fillHex: nextFill };
  });

  // 2. Calibrate text ink colors & physical font sizes
  const calibratedTexts = scene.texts.map((t) => {
    const x0 = (t.x / 1000) * W;
    const y0 = (t.y / 1000) * H;
    const tw = (t.w / 1000) * W;
    const th = (t.h / 1000) * H;

    let nextColor = t.colorHex;
    if (tw >= 8 && th >= 8) {
      // Estimate local background from perimeter corners of the text bbox
      const bgPts = [
        getPixel(x0 + 1, y0 + 1),
        getPixel(x0 + tw - 1, y0 + 1),
        getPixel(x0 + 1, y0 + th - 1),
        getPixel(x0 + tw - 1, y0 + th - 1),
      ];
      const bgR = bgPts.reduce((s, p) => s + p[0], 0) / 4;
      const bgG = bgPts.reduce((s, p) => s + p[1], 0) / 4;
      const bgB = bgPts.reduce((s, p) => s + p[2], 0) / 4;
      const bgLum = 0.299 * bgR + 0.587 * bgG + 0.114 * bgB;

      // Scan dense interior points for highest-contrast ink pixels
      const inkCandidates: { rgb: [number, number, number]; dist: number }[] = [];
      const stepsX = Math.min(28, Math.max(8, Math.round(tw / 3)));
      const stepsY = Math.min(14, Math.max(6, Math.round(th / 3)));
      for (let iy = 1; iy < stepsY; iy++) {
        for (let ix = 1; ix < stepsX; ix++) {
          const rgb = getPixel(x0 + (tw * ix) / stepsX, y0 + (th * iy) / stepsY);
          const d = colorDist(rgb, [bgR, bgG, bgB]);
          if (d > 48) {
            inkCandidates.push({ rgb, dist: d });
          }
        }
      }
      if (inkCandidates.length >= 3) {
        inkCandidates.sort((a, b) => b.dist - a.dist);
        const topK = inkCandidates.slice(0, Math.max(3, Math.floor(inkCandidates.length * 0.35)));
        const ir = topK.reduce((s, p) => s + p.rgb[0], 0) / topK.length;
        const ig = topK.reduce((s, p) => s + p.rgb[1], 0) / topK.length;
        const ib = topK.reduce((s, p) => s + p.rgb[2], 0) / topK.length;
        nextColor = rgbToHex(ir, ig, ib);
      } else if (bgLum < 105) {
        nextColor = "#FFFFFF";
      }
    }

    // Geometry-calibrated fontSizePt from slide box dimensions & line count
    const lines = t.text.split(/\r?\n/);
    const lineCount = Math.max(1, lines.length);
    const maxChars = Math.max(
      1,
      ...lines.map((ln) => {
        let len = 0;
        for (const ch of ln) {
          len += ch.charCodeAt(0) > 255 ? 1.85 : 1.0;
        }
        return len;
      })
    );

    const boxHInches = (t.h / 1000) * drawH;
    const boxWInches = (t.w / 1000) * drawW;
    const fitByH = ((boxHInches * 72) / lineCount) * 0.68;
    const fitByW = (boxWInches * 72) / Math.max(1.5, maxChars * 0.52);
    const geomPt = Math.min(fitByH, fitByW * 1.18);
    const blendedPt = geomPt * 0.68 + t.fontSizePt * 0.32;
    const finalPt = Math.max(6.5, Math.min(19.5, Number(blendedPt.toFixed(1))));

    return {
      ...t,
      colorHex: nextColor,
      fontSizePt: finalPt,
    };
  });

  return {
    ...scene,
    containers: calibratedContainers,
    texts: calibratedTexts,
  };
}

function cropPatchFromCanvas(
  sourceCanvas: HTMLCanvasElement,
  nx: number,
  ny: number,
  nw: number,
  nh: number
): string | null {
  const W = sourceCanvas.width;
  const H = sourceCanvas.height;
  const sx = Math.max(0, Math.round((nx / 1000) * W));
  const sy = Math.max(0, Math.round((ny / 1000) * H));
  const sw = Math.min(W - sx, Math.max(8, Math.round((nw / 1000) * W)));
  const sh = Math.min(H - sy, Math.max(8, Math.round((nh / 1000) * H)));
  if (sw <= 4 || sh <= 4) return null;

  const sub = document.createElement("canvas");
  sub.width = sw;
  sub.height = sh;
  const ctx = sub.getContext("2d");
  if (!ctx) return null;
  ctx.drawImage(sourceCanvas, sx, sy, sw, sh, 0, 0, sw, sh);
  return sub.toDataURL("image/png");
}

function buildCompactVlmImageDataUrl(sourceCanvas: HTMLCanvasElement): string {
  const maxSide = 1360;
  const scale = Math.min(
    1,
    maxSide / Math.max(sourceCanvas.width, sourceCanvas.height)
  );
  if (scale >= 0.99) {
    return sourceCanvas.toDataURL("image/jpeg", 0.86);
  }
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(sourceCanvas.width * scale));
  c.height = Math.max(1, Math.round(sourceCanvas.height * scale));
  const ctx = c.getContext("2d");
  if (!ctx) return sourceCanvas.toDataURL("image/jpeg", 0.86);
  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, c.width, c.height);
  ctx.drawImage(sourceCanvas, 0, 0, c.width, c.height);
  return c.toDataURL("image/jpeg", 0.86);
}

async function parseReconstructApiResponse(
  res: Response
): Promise<ReconstructedScene> {
  const rawTxt = await res.text();
  let payload: { scene?: ReconstructedScene; error?: string } = {};
  try {
    payload = JSON.parse(rawTxt) as { scene?: ReconstructedScene; error?: string };
  } catch {
    throw new Error(
      `接口返回非 JSON 响应 (HTTP ${res.status}): ${rawTxt.slice(0, 140)}`
    );
  }
  if (!res.ok || !payload.scene) {
    throw new Error(payload.error || `HTTP ${res.status}`);
  }
  return payload.scene;
}

export async function getOrReconstructScene(
  item: FigureItem,
  config: VlmClientConfig,
  signal?: AbortSignal
): Promise<PreparedReconstruction> {
  const cacheKey = `${item.id}::${config.provider}::${config.model}`;
  const cached = sceneCache.get(cacheKey);
  if (cached) return cached;

  const imgUrl = item.hd_url || item.thumb_url;
  const canvas = await loadFigureToHiResCanvas(imgUrl);
  const fullImageDataUrl = canvas.toDataURL("image/jpeg", 0.93);
  const vlmImageDataUrl = buildCompactVlmImageDataUrl(canvas);

  const res = await fetch("/api/pptx-reconstruct", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    signal,
    body: JSON.stringify({
      imageBase64: vlmImageDataUrl,
      mimeType: "image/jpeg",
      paperTitle: item.paper_title,
      provider: config.provider,
      baseUrl: config.baseUrl,
      apiKey: config.apiKey,
      model: config.model,
    }),
  });

  const sceneFromApi = await parseReconstructApiResponse(res);

  const slideW = 13.333;
  const aspect = canvas.width / Math.max(1, canvas.height);
  const slideH = Math.max(4.8, Math.min(9.2, Number((slideW / aspect).toFixed(3))));
  const drawW = slideW - 0.56;
  const drawH = slideH - 0.48;

  const calibratedScene = calibrateSceneFromPixels(
    sceneFromApi,
    canvas,
    drawW,
    drawH
  );

  const patchDataUrls = calibratedScene.imagePatches.map((p) =>
    cropPatchFromCanvas(canvas, p.x, p.y, p.w, p.h)
  );

  const prepared: PreparedReconstruction = {
    scene: calibratedScene,
    canvasW: canvas.width,
    canvasH: canvas.height,
    fullImageDataUrl,
    patchDataUrls,
    slideW,
    slideH,
  };
  sceneCache.set(cacheKey, prepared);
  return prepared;
}

/**
 * Reconstruct any user-uploaded image or PDF-extracted figure DataURL into a
 * pixel-calibrated 1:1 editable vector scene (ready for live SVG preview, Visio .vsdx & PPT .pptx).
 */
export async function reconstructCustomImageDataUrl(
  imageDataUrl: string,
  title: string,
  config: VlmClientConfig
): Promise<PreparedReconstruction> {
  const canvas = await loadFigureToHiResCanvas(imageDataUrl);
  const fullImageDataUrl = canvas.toDataURL("image/jpeg", 0.93);
  const vlmImageDataUrl = buildCompactVlmImageDataUrl(canvas);

  const res = await fetch("/api/pptx-reconstruct", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      imageBase64: vlmImageDataUrl,
      mimeType: "image/jpeg",
      paperTitle: title || "Uploaded Academic Diagram",
      provider: config.provider,
      baseUrl: config.baseUrl,
      apiKey: config.apiKey,
      model: config.model,
    }),
  });

  const sceneFromApi = await parseReconstructApiResponse(res);

  const slideW = 13.333;
  const aspect = canvas.width / Math.max(1, canvas.height);
  const slideH = Math.max(4.8, Math.min(9.2, Number((slideW / aspect).toFixed(3))));
  const drawW = slideW - 0.56;
  const drawH = slideH - 0.48;

  const calibratedScene = calibrateSceneFromPixels(
    sceneFromApi,
    canvas,
    drawW,
    drawH
  );

  const patchDataUrls = calibratedScene.imagePatches.map((p) =>
    cropPatchFromCanvas(canvas, p.x, p.y, p.w, p.h)
  );

  return {
    scene: calibratedScene,
    canvasW: canvas.width,
    canvasH: canvas.height,
    fullImageDataUrl,
    patchDataUrls,
    slideW,
    slideH,
  };
}
