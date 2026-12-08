import type { ReconstructedScene } from "@/lib/reconstruct-core";
import type { VlmClientConfig } from "./scene-reconstruct";

export type SkillReconstructMode = "streaming_api" | "local_agent";

export interface ManualPatchBox {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
  label: string;
}

export interface SkillStreamParams {
  mode: SkillReconstructMode;
  target: "visio" | "ppt";
  title: string;
  imageDataUrl: string;
  openDesktop: boolean;
  enableVisualReview: boolean;
  manualPatches?: ManualPatchBox[];
  vlmConfig: VlmClientConfig;
  signal?: AbortSignal;
  onStage?: (msg: string, stageKey: string) => void;
  onLog?: (line: string) => void;
  onPreview?: (data: {
    round: number;
    scene?: ReconstructedScene;
    renderedPngDataUrl?: string | null;
    visioSvg?: string | null;
    similarityPct?: number;
    report?: Record<string, unknown>;
  }) => void;
}

export interface SkillStreamDoneResult {
  mode: SkillReconstructMode;
  target: "visio" | "ppt";
  skill: string;
  fileName: string;
  scene?: ReconstructedScene;
  patchDataUrls?: (string | null)[];
  renderedPngDataUrl?: string | null;
  visioSvg?: string | null;
  similarityPct?: number;
  openedOnDesktop: boolean;
  rounds?: number;
  bestRound?: number;
  savedPath?: string;
  report?: Record<string, unknown>;
}

export async function prepareCompactUpload(
  dataUrl: string
): Promise<{
  imageBase64: string;
  mimeType: string;
  canvasW: number;
  canvasH: number;
  slideW: number;
  slideH: number;
}> {
  return await new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      const natW = img.naturalWidth || img.width || 1600;
      const natH = img.naturalHeight || img.height || 900;
      const scale = Math.min(1, 1360 / Math.max(natW, natH));
      const w = Math.max(1, Math.round(natW * scale));
      const h = Math.max(1, Math.round(natH * scale));
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        reject(new Error("无法初始化画布"));
        return;
      }
      ctx.fillStyle = "#FFFFFF";
      ctx.fillRect(0, 0, w, h);
      ctx.drawImage(img, 0, 0, w, h);
      const jpegUrl = canvas.toDataURL("image/jpeg", 0.88);
      const slideW = 13.333;
      const slideH = Math.max(
        4.8,
        Math.min(9.2, Number((slideW / (w / Math.max(1, h))).toFixed(3)))
      );
      resolve({
        imageBase64: jpegUrl,
        mimeType: "image/jpeg",
        canvasW: w,
        canvasH: h,
        slideW,
        slideH,
      });
    };
    img.onerror = () => reject(new Error("无法读取上传的图片"));
    img.src = dataUrl;
  });
}

function downloadBase64File(
  base64: string,
  fileName: string,
  target: "visio" | "ppt"
): void {
  const bin = atob(base64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  const mimeType =
    target === "ppt"
      ? "application/vnd.openxmlformats-officedocument.presentationml.presentation"
      : "application/vnd.ms-visio.drawing.main+xml";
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

export async function runDualModeSkillReconstruct(
  params: SkillStreamParams
): Promise<SkillStreamDoneResult & { canvasW: number; canvasH: number; slideW: number; slideH: number }> {
  const prepImg = await prepareCompactUpload(params.imageDataUrl);

  const res = await fetch("/api/skill-reconstruct-stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    signal: params.signal,
    body: JSON.stringify({
      mode: params.mode,
      target: params.target,
      title: params.title,
      imageBase64: prepImg.imageBase64,
      mimeType: prepImg.mimeType,
      canvasW: prepImg.canvasW,
      canvasH: prepImg.canvasH,
      slideW: prepImg.slideW,
      slideH: prepImg.slideH,
      openDesktop: params.openDesktop,
      enableVisualReview: params.enableVisualReview,
      manualPatches: params.manualPatches?.map(({ x, y, w, h, label }) => ({
        x,
        y,
        w,
        h,
        label,
      })),
      provider: params.vlmConfig.provider,
      baseUrl: params.vlmConfig.baseUrl,
      apiKey: params.vlmConfig.apiKey,
      model: params.vlmConfig.model,
    }),
  });

  if (!res.ok) {
    const txt = await res.text();
    let errMsg = `HTTP ${res.status}`;
    try {
      const obj = JSON.parse(txt) as { error?: string };
      if (obj.error) errMsg = obj.error;
    } catch {
      if (txt.trim()) errMsg = txt.slice(0, 200);
    }
    throw new Error(errMsg);
  }

  if (!res.body) {
    throw new Error("流式通道不可用");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let donePayload: (SkillStreamDoneResult & { fileBase64?: string }) | null = null;
  let streamError: { error: string; code?: string } | null = null;

  const processBlock = (block: string) => {
    const lines = block.split(/\r?\n/);
    let eventName = "message";
    const dataLines: string[] = [];
    for (const ln of lines) {
      if (ln.startsWith("event:")) {
        eventName = ln.slice(6).trim();
      } else if (ln.startsWith("data:")) {
        dataLines.push(ln.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    let payload: Record<string, unknown>;
    try {
      payload = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
    } catch {
      return;
    }

    if (eventName === "stage") {
      params.onStage?.(String(payload.message || ""), String(payload.stage || ""));
    } else if (eventName === "log") {
      params.onLog?.(String(payload.text || ""));
    } else if (eventName === "preview") {
      params.onPreview?.({
        round: Number(payload.round || 1),
        scene: payload.scene as ReconstructedScene | undefined,
        renderedPngDataUrl: (payload.renderedPngDataUrl as string | null) ?? null,
        visioSvg: (payload.visioSvg as string | null) ?? null,
        similarityPct:
          typeof payload.similarityPct === "number" ? payload.similarityPct : undefined,
        report: payload.report as Record<string, unknown> | undefined,
      });
    } else if (eventName === "done") {
      donePayload = payload as unknown as SkillStreamDoneResult & { fileBase64?: string };
    } else if (eventName === "error") {
      streamError = {
        error: String(payload.error || "执行失败"),
        code: typeof payload.code === "string" ? payload.code : undefined,
      };
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() || "";
    for (const part of parts) {
      if (part.trim() && !part.trim().startsWith(":")) {
        processBlock(part);
      }
    }
  }
  if (buffer.trim() && !buffer.trim().startsWith(":")) {
    processBlock(buffer);
  }

  if (streamError) {
    const err = new Error((streamError as { error: string; code?: string }).error) as Error & {
      code?: string;
    };
    err.code = (streamError as { error: string; code?: string }).code;
    throw err;
  }

  if (!donePayload) {
    throw new Error("流式连接已断开，未收到最终生成结果");
  }

  const finalRes = donePayload as SkillStreamDoneResult & { fileBase64?: string };
  if (finalRes.fileBase64) {
    downloadBase64File(finalRes.fileBase64, finalRes.fileName, finalRes.target);
  }

  return {
    ...finalRes,
    canvasW: prepImg.canvasW,
    canvasH: prepImg.canvasH,
    slideW: prepImg.slideW,
    slideH: prepImg.slideH,
  };
}
