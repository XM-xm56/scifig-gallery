import { spawn, type ChildProcess } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { parseAndRepairJsonObject } from "@/lib/json-repair";
import {
  resolveRepoRoot as resolveRepoRootShared,
  runPythonArgs,
} from "@/lib/python-runner";
import { streamVlmText } from "@/lib/vlm-stream";
import {
  RECONSTRUCT_SYSTEM_PROMPT,
  VISUAL_CORRECTOR_SYSTEM_PROMPT,
  sanitizeReconstructedScene,
  type ReconstructedScene,
} from "@/lib/reconstruct-core";

export interface ReconstructRequestInput {
  mode?: "local_agent" | "streaming_api";
  target?: "visio" | "ppt";
  title?: string;
  imageBase64?: string;
  mimeType?: string;
  canvasW?: number;
  canvasH?: number;
  slideW?: number;
  slideH?: number;
  openDesktop?: boolean;
  enableVisualReview?: boolean;
  manualPatches?: Array<{
    x: number;
    y: number;
    w: number;
    h: number;
    label?: string;
  }>;
  provider?: "openai_compatible" | "gemini";
  baseUrl?: string;
  apiKey?: string;
  model?: string;
  // Optional UI metadata for background dock & re-opening figure modal
  figureId?: string;
  figureTitle?: string;
  figureVenue?: string;
  thumbUrl?: string;
}

export interface ReconstructDonePayload {
  mode: "local_agent" | "streaming_api";
  target: "visio" | "ppt";
  skill: string;
  fileName: string;
  fileBase64: string;
  scene?: ReconstructedScene;
  patchDataUrls?: (string | null)[];
  renderedPngDataUrl?: string | null;
  visioSvg?: string | null;
  similarityPct?: number;
  report?: Record<string, unknown>;
  rounds?: number;
  bestRound?: number;
  openedOnDesktop: boolean;
  savedPath: string;
}

export interface ReconstructPipelineCallbacks {
  onStage?: (stage: string, message: string) => void;
  onLog?: (text: string) => void;
  onPreview?: (data: {
    round: number;
    scene?: ReconstructedScene;
    renderedPngDataUrl?: string | null;
    visioSvg?: string | null;
    similarityPct?: number;
    report?: Record<string, unknown>;
  }) => void;
}

export type JobStatus = "running" | "done" | "error" | "cancelled";

export interface ReconstructJobSnapshot {
  jobId: string;
  figureId: string | null;
  figureTitle: string;
  figureVenue: string | null;
  thumbUrl: string | null;
  mode: "local_agent" | "streaming_api";
  target: "visio" | "ppt";
  status: JobStatus;
  stageKey: string;
  stageMsg: string;
  logs: string[];
  similarityPct: number | null;
  renderedPreviewPng: string | null;
  fileName: string | null;
  savedPath: string | null;
  downloadUrl: string | null;
  openedOnDesktop: boolean;
  rounds: number | null;
  bestRound: number | null;
  error: string | null;
  errorCode: string | null;
  createdAt: string;
  updatedAt: string;
  finishedAt: string | null;
}

export type JobEventPacket = {
  event: "snapshot" | "stage" | "log" | "preview" | "done" | "error" | "cancelled";
  data: Record<string, unknown>;
};

interface InternalJobRecord {
  snapshot: ReconstructJobSnapshot;
  abortController: AbortController;
  listeners: Set<(packet: JobEventPacket) => void>;
}

const MAX_RETAINED_JOBS = 25;
const MAX_LOGS_PER_JOB = 40;

export function resolveRepoRoot(): string {
  return resolveRepoRootShared();
}

function safeSlug(text: string): string {
  return (
    (text || "")
      .replace(/[^a-zA-Z0-9\u4e00-\u9fa5_-]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 42) || "SciFig_Replica"
  );
}

export async function fileExists(p: string): Promise<boolean> {
  try {
    await fs.access(p);
    return true;
  } catch {
    return false;
  }
}

export async function findClaudeBinary(): Promise<string | null> {
  const userProfile = process.env.USERPROFILE || os.homedir();
  const candidates = [
    process.env.CLAUDE_EXECUTABLE,
    path.join(userProfile, ".local", "bin", "claude.exe"),
    "claude.exe",
    "claude",
  ].filter((x): x is string => Boolean(x));

  for (const bin of candidates) {
    if (path.isAbsolute(bin)) {
      if (await fileExists(bin)) return bin;
    } else {
      return bin;
    }
  }
  return null;
}

function killProcessTree(child: ChildProcess | null): void {
  if (!child || !child.pid) return;
  try {
    if (process.platform === "win32") {
      spawn("taskkill", ["/PID", String(child.pid), "/T", "/F"], {
        windowsHide: true,
        stdio: "ignore",
      });
    } else {
      child.kill("SIGKILL");
    }
  } catch {
    // ignore
  }
}

function openFileOnDesktop(filePath: string): Promise<boolean> {
  return new Promise((resolve) => {
    try {
      if (process.platform === "win32") {
        const child = spawn("cmd.exe", ["/c", "start", "", filePath], {
          windowsHide: true,
          detached: true,
          stdio: "ignore",
        });
        child.on("error", () => resolve(false));
        child.unref();
        resolve(true);
        return;
      }
      if (process.platform === "darwin") {
        const child = spawn("open", [filePath], { detached: true, stdio: "ignore" });
        child.on("error", () => resolve(false));
        child.unref();
        resolve(true);
        return;
      }
      resolve(false);
    } catch {
      resolve(false);
    }
  });
}

function runPythonScript(
  scriptPath: string,
  args: string[],
  signal?: AbortSignal
): Promise<{ stdout: string; stderr: string; code: number }> {
  return runPythonArgs([scriptPath, ...args], {
    signal,
    missingErrorMessage: "未找到可用的 Python 环境",
  });
}

async function findNewestFileWithExt(dir: string, ext: string): Promise<string | null> {
  const targetExt = ext.toLowerCase();
  let bestPath: string | null = null;
  let bestMtime = -1;

  const walk = async (cur: string, depth: number) => {
    if (depth > 3) return;
    let entries;
    try {
      entries = await fs.readdir(cur, { withFileTypes: true });
    } catch {
      return;
    }
    for (const ent of entries) {
      const full = path.join(cur, ent.name);
      if (ent.isDirectory()) {
        await walk(full, depth + 1);
      } else if (ent.isFile() && ent.name.toLowerCase().endsWith(targetExt)) {
        try {
          const st = await fs.stat(full);
          if (st.mtimeMs > bestMtime) {
            bestMtime = st.mtimeMs;
            bestPath = full;
          }
        } catch {
          // ignore
        }
      }
    }
  };

  await walk(dir, 0);
  return bestPath;
}

export class CodedReconstructError extends Error {
  code?: string;
  constructor(message: string, code?: string) {
    super(message);
    this.name = "CodedReconstructError";
    this.code = code;
  }
}

export function validateReconstructInput(body: ReconstructRequestInput): string | null {
  const mode = body.mode === "local_agent" ? "local_agent" : "streaming_api";
  const imageBase64 = (body.imageBase64 || "").replace(/^data:[^;]+;base64,/, "").trim();
  if (!imageBase64) {
    return "缺少待复刻图片数据";
  }

  if (mode === "streaming_api") {
    const provider =
      body.provider ||
      (process.env.GEMINI_API_KEY && !process.env.VLM_API_KEY
        ? "gemini"
        : "openai_compatible");
    const apiKey =
      provider === "gemini"
        ? (body.apiKey || process.env.GEMINI_API_KEY || "").trim()
        : (
            body.apiKey ||
            process.env.VLM_API_KEY ||
            process.env.OPENAI_API_KEY ||
            ""
          ).trim();
    if (!apiKey) {
      return "请先点击右上角「AI 配置」填入多模态视觉 API Key（如 Qwen-VL-Max / GPT-4o / Gemini 2.5）。";
    }
    const model = (
      body.model ||
      process.env.VLM_MODEL ||
      (provider === "gemini" ? "gemini-2.5-flash" : "qwen-vl-max-latest")
    ).trim();
    if (
      provider === "openai_compatible" &&
      /^(deepseek-(chat|reasoner|v3|r1)|qwen-(plus|turbo|max)(?!-vl)|gpt-3\.5)/i.test(model)
    ) {
      return `当前模型「${model}」仅支持纯文本，无法识图！请在「AI 配置」切换为 Qwen-VL-Max、GPT-4o 或 Gemini 2.5。`;
    }
  }

  return null;
}

export async function executeReconstructPipeline(
  body: ReconstructRequestInput,
  signal: AbortSignal,
  callbacks: ReconstructPipelineCallbacks
): Promise<ReconstructDonePayload> {
  const mode = body.mode === "local_agent" ? "local_agent" : "streaming_api";
  const target = body.target === "ppt" ? "ppt" : "visio";
  const openDesktop = body.openDesktop !== false;
  const enableVisualReview = body.enableVisualReview !== false;
  const title = (body.title || "SciFig 1:1 Replica").trim();
  const mimeType = body.mimeType || "image/jpeg";
  const imageBase64 = (body.imageBase64 || "").replace(/^data:[^;]+;base64,/, "").trim();

  if (!imageBase64) {
    throw new CodedReconstructError("缺少待复刻图片数据");
  }

  const repoRoot = resolveRepoRoot();
  const slug = safeSlug(title);
  const runSuffix = crypto.randomBytes(2).toString("hex");
  const runId = `${new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19)}_${slug.slice(0, 18)}_${runSuffix}`;
  const runDir = path.join(repoRoot, "exports", "skill_runs", runId);
  const srcDir = path.join(runDir, "source");
  const outDir = path.join(runDir, "out");
  await fs.mkdir(srcDir, { recursive: true });
  await fs.mkdir(outDir, { recursive: true });

  const imgExt = mimeType.includes("png") ? "png" : "jpg";
  const stagedImagePath = path.join(srcDir, `original.${imgExt}`);
  await fs.writeFile(stagedImagePath, Buffer.from(imageBase64, "base64"));

  const manualPatches = Array.isArray(body.manualPatches)
    ? body.manualPatches
        .filter(
          (p) =>
            p &&
            Number.isFinite(Number(p.x)) &&
            Number.isFinite(Number(p.y)) &&
            Number(p.w) >= 8 &&
            Number(p.h) >= 8
        )
        .slice(0, 12)
        .map((p, idx) => ({
          x: Math.max(0, Math.min(992, Math.round(Number(p.x)))),
          y: Math.max(0, Math.min(992, Math.round(Number(p.y)))),
          w: Math.max(8, Math.min(1000, Math.round(Number(p.w)))),
          h: Math.max(8, Math.min(1000, Math.round(Number(p.h)))),
          label: String(p.label || `结果图截图 #${idx + 1}`).slice(0, 50),
        }))
    : [];

  const manualPatchesJsonPath = path.join(srcDir, "manual_patches.json");
  if (manualPatches.length > 0) {
    await fs.writeFile(
      manualPatchesJsonPath,
      JSON.stringify(manualPatches, null, 2),
      "utf8"
    );
    callbacks.onLog?.(
      `已锁定 ${manualPatches.length} 处用户框选的原图结果截图区域，复刻时将高清裁剪嵌入并避免重复绘制。`
    );
  }

  const manualPatchesPromptNote =
    manualPatches.length > 0
      ? `\nUSER-LOCKED RESULT-FIGURE SCREENSHOT REGIONS (in 0..1000 coordinates): ${JSON.stringify(
          manualPatches
        )}. High-resolution original image crops will be automatically inserted at these exact boxes! DO NOT draw fake vector curves, axes, or boxes inside these locked regions — keep them clean inside "imagePatches".`
      : "";

  const throwIfAborted = () => {
    if (signal.aborted) {
      const err = new Error("任务已取消");
      err.name = "AbortError";
      throw err;
    }
  };

  // ==================== MODE A: LOCAL CLAUDE CODE SKILL AGENT ====================
  if (mode === "local_agent") {
    const claudeBin = await findClaudeBinary();
    if (!claudeBin) {
      throw new CodedReconstructError(
        "未在本机找到 Claude Code CLI (claude.exe)。请先安装并登录 Claude Code，或切换为「流式 API + 视觉自检」模式。"
      );
    }

    const skillLabel =
      target === "ppt" ? "Scientific Illustrator (PPT COM)" : "Visiomaster (Visio COM)";
    callbacks.onStage?.(
      "agent_start",
      `正在拉起本机 Claude Code 执行 ${skillLabel} 控屏 1:1 复刻...`
    );
    callbacks.onLog?.(`原图已落盘：${stagedImagePath}`);

    const prompt =
      target === "ppt"
        ? [
            `You are running in non-interactive local desktop mode on Windows inside workspace "${repoRoot}".`,
            `Read and follow the skill instructions in ".agents/skills/recreate-scientific-figure/SKILL.md" and ".agents/skills/edit-powerpoint-live/SKILL.md".`,
            `Reference image to recreate 1:1 as a maximally editable PowerPoint slide: "${stagedImagePath}".`,
            `Requirements:`,
            `1. Use the Windows PowerPoint COM bridge ("skills/scientific-illustrator/plugins/scientific-illustrator/scripts/powerpoint-bridge.ps1") so PowerPoint is controlled visibly on desktop (${openDesktop ? "keep the PowerPoint window visible and open at the end" : "save cleanly"}).`,
            `2. Rebuild the figure panel-by-panel with Designer -> Drawer -> Reviewer -> Corrector rounds. Export rendered PNG snapshots and visually compare against "${stagedImagePath}" to fix alignment, overlaps, typography, colors, and connectors until 1:1.`,
            `3. Save the final editable PowerPoint deck to "${path.join(outDir, "replica.pptx")}" AND export Slide 1 PNG preview to "${path.join(outDir, "replica.png")}".`,
            `4. Keep every box, connector, and label natively editable; never flatten or paste the whole original image onto Slide 1.`,
          ].join("\n")
        : [
            `You are running in non-interactive local desktop mode on Windows inside workspace "${repoRoot}".`,
            `Read and follow the Visiomaster skill instructions in "skills/Visiomaster/SKILL.md" and "skills/Visiomaster/references/scene-schema.md".`,
            `Reference image to recreate 1:1 as an editable Visio drawing: "${stagedImagePath}".`,
            `Requirements:`,
            `1. Stage/inspect "${stagedImagePath}", author a pixel-space Visiomaster scene.json in "${runDir}" with complete visual inventory and arrow plan, validate via "skills/Visiomaster/scripts/scene_validate.py" and "skills/Visiomaster/scripts/scene_audit.py".`,
            `2. Render using "skills/Visiomaster/scripts/scene_to_visio.py <scene.json> --output-dir "${outDir}" --basename replica${openDesktop ? " --visible --keep-open" : ""}" to control local Microsoft Visio COM.`,
            `3. Visually compare the rendered "${path.join(outDir, "replica.png")}" against "${stagedImagePath}" and refine scene.json across at least 1 correction round until 1:1.`,
            `4. Ensure final deliverables exist at "${path.join(outDir, "replica.vsdx")}", "${path.join(outDir, "replica.svg")}", and "${path.join(outDir, "replica.png")}".`,
          ].join("\n");

    const cleanEnv: NodeJS.ProcessEnv = { ...process.env };
    delete cleanEnv.CLAUDECODE;
    delete cleanEnv.CLAUDE_CODE_ENTRYPOINT;

    const child = spawn(
      claudeBin,
      [
        "-p",
        prompt,
        "--output-format",
        "stream-json",
        "--verbose",
        "--dangerously-skip-permissions",
      ],
      {
        cwd: repoRoot,
        windowsHide: true,
        stdio: ["ignore", "pipe", "pipe"],
        env: cleanEnv,
      }
    );

    const onAbort = () => {
      killProcessTree(child);
    };
    if (signal.aborted) {
      onAbort();
      throwIfAborted();
    }
    signal.addEventListener("abort", onAbort, { once: true });

    let lineBuf = "";
    let stderrBuf = "";
    let notLoggedIn = false;

    child.stdout.on("data", (chunk: Buffer) => {
      lineBuf += chunk.toString("utf8");
      const lines = lineBuf.split(/\r?\n/);
      lineBuf = lines.pop() || "";
      for (const rawLine of lines) {
        const line = rawLine.trim();
        if (!line) continue;
        if (/not logged in|please run \/login/i.test(line)) {
          notLoggedIn = true;
        }
        try {
          const ev = JSON.parse(line) as Record<string, unknown>;
          const evType = String(ev.type || "");
          if (evType === "assistant") {
            const msg = ev.message as { content?: Array<Record<string, unknown>> } | undefined;
            for (const blk of msg?.content || []) {
              if (blk.type === "text" && typeof blk.text === "string") {
                const txt = blk.text.trim();
                if (txt) callbacks.onLog?.(txt.slice(0, 320));
              } else if (blk.type === "tool_use") {
                const tName = String(blk.name || "tool");
                const inp = blk.input as Record<string, unknown> | undefined;
                const detail =
                  typeof inp?.command === "string"
                    ? inp.command.slice(0, 120)
                    : typeof inp?.file_path === "string"
                      ? path.basename(inp.file_path)
                      : "";
                callbacks.onStage?.(
                  "agent_tool",
                  `Agent 正在执行 ${tName}${detail ? `：${detail}` : ""}`
                );
              }
            }
          } else if (evType === "result") {
            const resTxt = String(ev.result || "");
            if (/not logged in|please run \/login/i.test(resTxt)) {
              notLoggedIn = true;
            }
            if (resTxt) callbacks.onLog?.(resTxt.slice(0, 360));
          }
        } catch {
          callbacks.onLog?.(line.slice(0, 280));
        }
      }
    });

    child.stderr.on("data", (chunk: Buffer) => {
      const s = chunk.toString("utf8");
      stderrBuf += s;
      if (/not logged in|please run \/login/i.test(s)) {
        notLoggedIn = true;
      }
    });

    const exitCode = await new Promise<number>((resolve) => {
      child.on("close", (c) => resolve(c ?? 1));
      child.on("error", () => resolve(1));
    });
    signal.removeEventListener("abort", onAbort);

    throwIfAborted();

    if (notLoggedIn) {
      throw new CodedReconstructError(
        "本机 Claude Code 尚未登录：请在终端运行 `claude` 并执行 `/login` 登录即可启用全自动控屏 Skill；或立即切换为「流式 API + 视觉自检」模式，同样支持打开电脑 PPT/Visio 窗口实时复刻！",
        "CLAUDE_NOT_LOGGED_IN"
      );
    }

    const targetExt = target === "ppt" ? ".pptx" : ".vsdx";
    const outFile =
      (await findNewestFileWithExt(outDir, targetExt)) ||
      (await findNewestFileWithExt(runDir, targetExt));

    if (!outFile) {
      throw new CodedReconstructError(
        `本机 Agent 已结束 (exit ${exitCode})，但未在输出目录找到 ${targetExt} 文件。${stderrBuf.slice(0, 240)}`
      );
    }

    const fileBuf = await fs.readFile(outFile);
    const pngFile =
      (await findNewestFileWithExt(outDir, ".png")) ||
      (await findNewestFileWithExt(runDir, ".png"));
    const svgFile =
      target === "visio"
        ? (await findNewestFileWithExt(outDir, ".svg")) ||
          (await findNewestFileWithExt(runDir, ".svg"))
        : null;

    const renderedPngDataUrl =
      pngFile && pngFile !== stagedImagePath
        ? `data:image/png;base64,${(await fs.readFile(pngFile)).toString("base64")}`
        : null;
    const visioSvg = svgFile ? await fs.readFile(svgFile, "utf8") : null;
    const fileName = `SciFig_${slug}_${target === "ppt" ? "SciIllustrator" : "Visiomaster"}${targetExt}`;

    return {
      mode: "local_agent",
      target,
      skill: target === "ppt" ? "scientific-illustrator" : "Visiomaster",
      fileName,
      fileBase64: fileBuf.toString("base64"),
      renderedPngDataUrl,
      visioSvg,
      openedOnDesktop: openDesktop,
      savedPath: outFile,
      report: {
        skill: target === "ppt" ? "scientific-illustrator" : "Visiomaster",
        mode: "local_agent",
        savedPath: outFile,
      },
    };
  }

  // ==================== MODE B: STREAMING API + VISUAL SELF-CHECK LOOP ====================
  const provider =
    body.provider ||
    (process.env.GEMINI_API_KEY && !process.env.VLM_API_KEY
      ? "gemini"
      : "openai_compatible");
  const apiKey =
    provider === "gemini"
      ? (body.apiKey || process.env.GEMINI_API_KEY || "").trim()
      : (
          body.apiKey ||
          process.env.VLM_API_KEY ||
          process.env.OPENAI_API_KEY ||
          ""
        ).trim();

  if (!apiKey) {
    throw new CodedReconstructError(
      "请先点击右上角「AI 配置」填入多模态视觉 API Key（如 Qwen-VL-Max / GPT-4o / Gemini 2.5）。"
    );
  }

  const model = (
    body.model ||
    process.env.VLM_MODEL ||
    (provider === "gemini" ? "gemini-2.5-flash" : "qwen-vl-max-latest")
  ).trim();

  if (
    provider === "openai_compatible" &&
    /^(deepseek-(chat|reasoner|v3|r1)|qwen-(plus|turbo|max)(?!-vl)|gpt-3\.5)/i.test(model)
  ) {
    throw new CodedReconstructError(
      `当前模型「${model}」仅支持纯文本，无法识图！请在「AI 配置」切换为 Qwen-VL-Max、GPT-4o 或 Gemini 2.5。`
    );
  }

  const canvasW = Number(body.canvasW) || 1600;
  const canvasH = Number(body.canvasH) || 900;
  const slideW = Number(body.slideW) || 13.333;
  const slideH =
    Number(body.slideH) ||
    Math.max(
      4.2,
      Math.min(10.0, Number((slideW / (canvasW / Math.max(1, canvasH))).toFixed(3)))
    );
  const fullImageDataUrl = `data:${mimeType};base64,${imageBase64}`;
  const visionToolScript = path.join(
    repoRoot,
    "pipeline",
    "scripts",
    "reconstruct_vision_tools.py"
  );

  // Stage 0: Generate precision 0..1000 coordinate-ruled input image for VLM grounding
  const griddedPath = path.join(srcDir, "original_gridded.jpg");
  let vlmInputBase64 = imageBase64;
  let vlmInputMime = mimeType;
  try {
    const gridRes = await runPythonScript(
      visionToolScript,
      ["make-grid", stagedImagePath, griddedPath],
      signal
    );
    if (gridRes.code === 0 && (await fileExists(griddedPath))) {
      vlmInputBase64 = (await fs.readFile(griddedPath)).toString("base64");
      vlmInputMime = "image/jpeg";
      callbacks.onLog?.("已叠加 0..1000 精密坐标标尺网格，用于像素级坐标读数。");
    }
  } catch (e) {
    throwIfAborted();
    void e;
  }

  // Helper: Pixel color calibration + high-res imagePatch cropping from clean original
  const calibrateAndCropScene = async (
    rawScene: ReconstructedScene,
    roundDir: string
  ): Promise<{ scene: ReconstructedScene; patchDataUrls: (string | null)[] }> => {
    const rawPath = path.join(roundDir, "scene_raw.json");
    const calPath = path.join(roundDir, "scene_calibrated.json");
    const patchDir = path.join(roundDir, "patches");
    await fs.writeFile(rawPath, JSON.stringify(rawScene), "utf8");
    try {
      const calArgs = [
        "calibrate-and-crop",
        stagedImagePath,
        rawPath,
        calPath,
        patchDir,
      ];
      if (manualPatches.length > 0) {
        calArgs.push("--manual-patches", manualPatchesJsonPath);
      }
      const calRes = await runPythonScript(visionToolScript, calArgs, signal);
      if (calRes.code === 0 && (await fileExists(calPath))) {
        const parsed = JSON.parse(await fs.readFile(calPath, "utf8")) as {
          scene: ReconstructedScene;
          patchDataUrls: (string | null)[];
          stats?: {
            calibratedFills?: number;
            calibratedTexts?: number;
            croppedPatches?: number;
          };
        };
        if (parsed.stats) {
          callbacks.onLog?.(
            `像素校色完成：校准 ${parsed.stats.calibratedFills ?? 0} 个填充色 · ${parsed.stats.calibratedTexts ?? 0} 处文字色 · 裁剪 ${parsed.stats.croppedPatches ?? 0} 张高清贴图`
          );
        }
        return {
          scene: parsed.scene,
          patchDataUrls: parsed.patchDataUrls || [],
        };
      }
    } catch (e) {
      throwIfAborted();
      void e;
    }
    return { scene: rawScene, patchDataUrls: [] };
  };

  // Helper: Compute pixel similarity & build vertically stacked ruled comparison sheet
  const compareRenderWithOriginal = async (
    renderPngPath: string,
    roundDir: string
  ): Promise<{
    similarityPct: number;
    worstRegions: Array<{ bbox: number[]; mismatchPct: number }>;
    compareBase64: string | null;
  }> => {
    const comparePath = path.join(roundDir, "compare_sheet.jpg");
    try {
      const cmpRes = await runPythonScript(
        visionToolScript,
        ["compare-render", stagedImagePath, renderPngPath, comparePath],
        signal
      );
      if (cmpRes.code === 0) {
        const idx = cmpRes.stdout.lastIndexOf("{");
        const info = idx >= 0 ? JSON.parse(cmpRes.stdout.slice(idx)) : {};
        const compareBase64 = (await fileExists(comparePath))
          ? (await fs.readFile(comparePath)).toString("base64")
          : null;
        return {
          similarityPct: Number(info.similarityPct ?? 0),
          worstRegions: Array.isArray(info.worstRegions) ? info.worstRegions : [],
          compareBase64,
        };
      }
    } catch (e) {
      throwIfAborted();
      void e;
    }
    return { similarityPct: 0, worstRegions: [], compareBase64: null };
  };

  // Helper: Invoke Python skill runner (fullBleed: true for exact 1:1 pixel correspondence!)
  const renderWithSkill = async (
    scene: ReconstructedScene,
    patchDataUrls: (string | null)[],
    roundNum: number,
    showDesktopNow: boolean,
    skipSvg = false
  ): Promise<{
    fileBuf: Buffer;
    pngPath: string | null;
    pngDataUrl: string | null;
    pngBase64: string | null;
    visioSvg: string | null;
    report: Record<string, unknown>;
    savedPath: string;
  }> => {
    const roundDir = path.join(outDir, `round_${roundNum}`);
    await fs.mkdir(roundDir, { recursive: true });
    const inputJsonPath = path.join(roundDir, "scene_input.json");
    await fs.writeFile(
      inputJsonPath,
      JSON.stringify({
        title,
        scene,
        canvasW,
        canvasH,
        slideW,
        slideH,
        fullBleed: true,
        fullImageDataUrl,
        patchDataUrls,
      }),
      "utf8"
    );

    if (target === "ppt") {
      const pptScript = path.join(
        repoRoot,
        "pipeline",
        "scripts",
        "run_scientific_illustrator_pptx.py"
      );
      const outPptx = path.join(roundDir, "replica.pptx");
      const outPng = path.join(roundDir, "replica.png");
      const args = [inputJsonPath, outPptx, "--render-png", outPng];
      if (showDesktopNow) args.push("--open-desktop");

      const { stdout, stderr, code } = await runPythonScript(pptScript, args, signal);
      if (code !== 0) {
        throw new CodedReconstructError(
          `Scientific Illustrator 执行失败: ${(stderr || stdout).slice(0, 320)}`
        );
      }
      let report: Record<string, unknown> = { skill: "scientific-illustrator" };
      try {
        const idx = stdout.lastIndexOf("{");
        if (idx >= 0) report = JSON.parse(stdout.slice(idx));
      } catch {
        // keep default
      }
      const fileBuf = await fs.readFile(outPptx);
      let pngBase64: string | null = null;
      const hasPng = await fileExists(outPng);
      if (hasPng) {
        pngBase64 = (await fs.readFile(outPng)).toString("base64");
      }
      return {
        fileBuf,
        pngPath: hasPng ? outPng : null,
        pngBase64,
        pngDataUrl: pngBase64 ? `data:image/png;base64,${pngBase64}` : null,
        visioSvg: null,
        report,
        savedPath: outPptx,
      };
    } else {
      const visioScript = path.join(
        repoRoot,
        "pipeline",
        "scripts",
        "run_visiomaster_vsdx.py"
      );
      const args = [inputJsonPath, roundDir, "replica"];
      if (showDesktopNow) {
        args.push("--visible", "--keep-open");
      }
      if (skipSvg) {
        args.push("--skip-svg");
      }
      const { stdout, stderr, code } = await runPythonScript(visioScript, args, signal);
      if (code !== 0) {
        throw new CodedReconstructError(
          `Visiomaster 执行失败: ${(stderr || stdout).slice(0, 320)}`
        );
      }
      let report: Record<string, unknown> = { skill: "Visiomaster" };
      try {
        const idx = stdout.lastIndexOf("{");
        if (idx >= 0) report = JSON.parse(stdout.slice(idx));
      } catch {
        // keep default
      }
      const outVsdx = path.join(roundDir, "replica.vsdx");
      const outPng = path.join(roundDir, "replica.png");
      const outSvg = path.join(roundDir, "replica.svg");
      const fileBuf = await fs.readFile(outVsdx);
      let pngBase64: string | null = null;
      const hasPng = await fileExists(outPng);
      if (hasPng) {
        pngBase64 = (await fs.readFile(outPng)).toString("base64");
      }
      const visioSvg = (await fileExists(outSvg))
        ? await fs.readFile(outSvg, "utf8")
        : null;
      return {
        fileBuf,
        pngPath: hasPng ? outPng : null,
        pngBase64,
        pngDataUrl: pngBase64 ? `data:image/png;base64,${pngBase64}` : null,
        visioSvg,
        report,
        savedPath: outVsdx,
      };
    }
  };

  // --- ROUND 1: Coordinate-Ruled Stream Extraction ---
  callbacks.onStage?.("round1_vlm", `第 1 轮 · 坐标标尺精读与流式拆解（${model}）...`);

  const round1UserPrompt = `Reverse-engineer this scientific paper figure ("${title}") into an exact 1:1 scene graph JSON using the blue 0..1000 X/Y coordinate ruler ticks around the image. Output "texts" FIRST (including ALL labels on the far right X:650..1000!), then "imagePatches", then "containers", then "connectors". Pay strict attention to: (1) reading exact box & arrow coordinates from the 0..1000 ruler, (2) ONLY setting "endArrow":"triangle" where a real arrowhead exists (keep undirected graph edges, MLP lines, matrix dividers & icon lines arrow-free!), (3) emitting decorative vector icons (e.g. document icons) or dense plots as tight "imagePatches", (4) merging multi-line labels with "\\n" for compact JSON, and (5) visual vertical bboxes (h > w) for ±90° rotated labels.${manualPatchesPromptNote}`;

  const rawR1 = await streamVlmText({
    provider,
    apiKey,
    baseUrl: body.baseUrl || process.env.VLM_BASE_URL,
    model,
    systemPrompt: RECONSTRUCT_SYSTEM_PROMPT,
    userPrompt: round1UserPrompt,
    images: [{ base64: vlmInputBase64, mimeType: vlmInputMime }],
    maxTokens: 16384,
    temperature: 0.05,
    idleTimeoutMs: 120_000,
    totalTimeoutMs: 360_000,
    signal,
    onProgress: ({ chars, reasoningChars }) => {
      const detail =
        chars > 0 ? `已流式生成 ${chars} 字符` : `深度思考中（${reasoningChars} 字符）`;
      callbacks.onStage?.("round1_vlm", `第 1 轮 · 坐标标尺流式拆解中（${detail}）...`);
    },
  });

  throwIfAborted();

  if (!rawR1.trim()) {
    throw new CodedReconstructError(
      `模型「${model}」未返回任何内容，请确认该模型支持图片输入。`
    );
  }

  const r1Dir = path.join(outDir, "round_1");
  await fs.mkdir(r1Dir, { recursive: true });
  const rawSceneR1 = sanitizeReconstructedScene(parseAndRepairJsonObject(rawR1));
  const calR1 = await calibrateAndCropScene(rawSceneR1, r1Dir);
  callbacks.onLog?.(
    `第 1 轮拆解完成：${calR1.scene.containers.length} 容器 · ${calR1.scene.connectors.length} 连线 · ${calR1.scene.texts.length} 文本 · ${calR1.scene.imagePatches.length} 贴图`
  );

  // --- ROUND 1: Full-Bleed COM Render + Pixel Similarity Diff ---
  const skillName = target === "ppt" ? "Scientific Illustrator" : "Visiomaster";
  callbacks.onStage?.(
    "round1_render",
    `第 1 轮 · 调用 ${skillName} 本机 COM 渲染并评测像素相似度...`
  );

  const maxRounds = enableVisualReview ? 3 : 1;
  let currentRender = await renderWithSkill(
    calR1.scene,
    calR1.patchDataUrls,
    1,
    openDesktop && maxRounds === 1,
    maxRounds > 1
  );
  let currentDiff = currentRender.pngPath
    ? await compareRenderWithOriginal(currentRender.pngPath, r1Dir)
    : { similarityPct: 0, worstRegions: [], compareBase64: null };

  let bestScene = calR1.scene;
  let bestPatches = calR1.patchDataUrls;
  let bestRender = currentRender;
  let bestSimilarity = currentDiff.similarityPct;
  let bestRound = 1;
  let roundsDone = 1;

  if (currentDiff.similarityPct > 0) {
    callbacks.onLog?.(`第 1 轮实拍像素相似度：${currentDiff.similarityPct.toFixed(1)}%`);
  }

  callbacks.onPreview?.({
    round: 1,
    scene: calR1.scene,
    renderedPngDataUrl: currentRender.pngDataUrl,
    visioSvg: currentRender.visioSvg,
    similarityPct: currentDiff.similarityPct,
    report: currentRender.report,
  });

  // --- ROUNDS 2..3: Iterative Visual-Diff Self-Correction Convergence ---
  for (let rNum = 2; rNum <= maxRounds; rNum++) {
    throwIfAborted();
    const hardFails = Number(bestRender.report.hardFailuresAfterCorrection ?? 0);
    const worstMissingInk = Math.max(
      0,
      ...currentDiff.worstRegions.map((rg) =>
        Number((rg as { missingInkPct?: number }).missingInkPct ?? 0)
      )
    );
    if (bestSimilarity >= 93.0 && hardFails === 0 && worstMissingInk < 15.0) {
      callbacks.onLog?.(
        `第 ${rNum - 1} 轮相似度已达 ${bestSimilarity.toFixed(1)}% 且质检 0 错误，提前收敛完成！`
      );
      break;
    }
    if (!currentDiff.compareBase64 && !currentRender.pngBase64) break;

    callbacks.onStage?.(
      `round${rNum}_vlm`,
      `第 ${rNum}/${maxRounds} 轮 · 标尺对比纠偏（当前相似度 ${bestSimilarity.toFixed(1)}%）...`
    );

    const worstDesc =
      currentDiff.worstRegions.length > 0
        ? currentDiff.worstRegions
            .map((rg) => {
              const extra =
                typeof (rg as { missingInkPct?: number }).missingInkPct === "number" &&
                (rg as { missingInkPct?: number }).missingInkPct! >= 25
                  ? ` missing_ink=${(rg as { missingInkPct?: number }).missingInkPct}% (MISSING ELEMENTS/TEXT!)`
                  : "";
              return `[x=${rg.bbox[0]}..${rg.bbox[2]}, y=${rg.bbox[1]}..${rg.bbox[3]}] mismatch=${rg.mismatchPct}%${extra}`;
            })
            .join("; ")
        : "inspect entire figure carefully";

    // Reorder bestScene with texts & imagePatches FIRST and strip default fields (~40% fewer input tokens, 100% lossless!)
    const stripDefaults = (sc: ReconstructedScene) => ({
      backgroundHex: sc.backgroundHex,
      defaultFontFamily: sc.defaultFontFamily,
      texts: sc.texts.map((t) => {
        const out: Record<string, unknown> = {
          text: t.text,
          x: Math.round(t.x),
          y: Math.round(t.y),
          w: Math.round(t.w),
          h: Math.round(t.h),
          fontSizePt: t.fontSizePt,
          colorHex: t.colorHex,
        };
        if (t.fontFamily && t.fontFamily !== sc.defaultFontFamily) out.fontFamily = t.fontFamily;
        if (t.bold) out.bold = true;
        if (t.italic) out.italic = true;
        if (t.align && t.align !== "center") out.align = t.align;
        if (t.rotationDeg) out.rotationDeg = t.rotationDeg;
        return out;
      }),
      imagePatches: sc.imagePatches.map((p) => ({
        x: Math.round(p.x),
        y: Math.round(p.y),
        w: Math.round(p.w),
        h: Math.round(p.h),
        label: p.label,
      })),
      containers: sc.containers.map((c) => {
        const out: Record<string, unknown> = {
          x: Math.round(c.x),
          y: Math.round(c.y),
          w: Math.round(c.w),
          h: Math.round(c.h),
          shape: c.shape,
          fillHex: c.fillHex,
          strokeHex: c.strokeHex,
        };
        if (c.fillOpacity !== undefined && c.fillOpacity < 0.99) out.fillOpacity = c.fillOpacity;
        if (c.strokeWidthPt !== undefined && c.strokeWidthPt !== 1) out.strokeWidthPt = c.strokeWidthPt;
        if (c.strokeStyle && c.strokeStyle !== "solid") out.strokeStyle = c.strokeStyle;
        if (c.cornerRadius) out.cornerRadius = c.cornerRadius;
        if (c.rotationDeg) out.rotationDeg = c.rotationDeg;
        return out;
      }),
      connectors: sc.connectors.map((ln) => {
        const out: Record<string, unknown> = {
          connectorType: ln.connectorType,
          colorHex: ln.colorHex,
        };
        if (ln.points) out.points = ln.points.map(([px, py]) => [Math.round(px), Math.round(py)]);
        if (ln.x !== undefined) out.x = Math.round(ln.x);
        if (ln.y !== undefined) out.y = Math.round(ln.y);
        if (ln.w !== undefined) out.w = Math.round(ln.w);
        if (ln.h !== undefined) out.h = Math.round(ln.h);
        if (ln.direction) out.direction = ln.direction;
        if (ln.fillHex) out.fillHex = ln.fillHex;
        if (ln.widthPt && ln.widthPt !== 1.2) out.widthPt = ln.widthPt;
        if (ln.style && ln.style !== "solid") out.style = ln.style;
        if (ln.startArrow && ln.startArrow !== "none") out.startArrow = ln.startArrow;
        if (ln.endArrow && ln.endArrow !== "none") out.endArrow = ln.endArrow;
        return out;
      }),
    });
    const compactSceneJson = JSON.stringify(stripDefaults(bestScene)).slice(0, 48000);
    const reviewPrompt = [
      `Round ${rNum} strict 1:1 visual correction for "${title}" (${target === "ppt" ? "PowerPoint" : "Visio"}).`,
      `Current composite visual score: ${bestSimilarity.toFixed(1)}%.`,
      `Highest-mismatch & missing-element regions to fix FIRST: ${worstDesc}.`,
      `Automated audit report: ${JSON.stringify(bestRender.report)}.`,
      `Current scene JSON (texts first): ${compactSceneJson}`,
      `Compare TOP HALF (IMAGE A, Original) vs BOTTOM HALF (IMAGE B, Current Render) using the shared 0..1000 blue ruler ticks. Fix EVERY missing label (especially on the right half!), remove EVERY spurious arrowhead on undirected graph/MLP/grid/icon lines, restore diagonal edges, fix shifted boxes/colors/vertical text, and emit "texts" FIRST in COMPLETE minified JSON.${manualPatchesPromptNote}`,
    ].join("\n");

    const reviewImages = currentDiff.compareBase64
      ? [{ base64: currentDiff.compareBase64, mimeType: "image/jpeg" }]
      : [
          { base64: vlmInputBase64, mimeType: vlmInputMime },
          { base64: currentRender.pngBase64!, mimeType: "image/png" },
        ];

    try {
      const rawRk = await streamVlmText({
        provider,
        apiKey,
        baseUrl: body.baseUrl || process.env.VLM_BASE_URL,
        model,
        systemPrompt: VISUAL_CORRECTOR_SYSTEM_PROMPT,
        userPrompt: reviewPrompt,
        images: reviewImages,
        maxTokens: 16384,
        temperature: 0.05,
        idleTimeoutMs: 120_000,
        totalTimeoutMs: 360_000,
        signal,
        onProgress: ({ chars, reasoningChars }) => {
          const detail =
            chars > 0
              ? `纠偏输出 ${chars} 字符`
              : `比对分析中（${reasoningChars} 字符）`;
          callbacks.onStage?.(
            `round${rNum}_vlm`,
            `第 ${rNum}/${maxRounds} 轮 · 视觉对比纠偏中（${detail}）...`
          );
        },
      });

      throwIfAborted();
      if (!rawRk.trim()) break;
      const rkDir = path.join(outDir, `round_${rNum}`);
      await fs.mkdir(rkDir, { recursive: true });
      const rawSceneRk = sanitizeReconstructedScene(parseAndRepairJsonObject(rawRk));

      const countArrowedConnectors = (sc: ReconstructedScene) =>
        sc.connectors.filter(
          (c) =>
            c.connectorType === "blockArrow" ||
            c.endArrow !== "none" ||
            c.startArrow !== "none"
        ).length;
      const prevTotal = bestScene.containers.length + bestScene.texts.length;
      const nextTotal = rawSceneRk.containers.length + rawSceneRk.texts.length;
      const prevArrows = countArrowedConnectors(bestScene);
      const nextArrows = countArrowedConnectors(rawSceneRk);
      const droppedTooManyConnectors =
        bestScene.connectors.length >= 4 &&
        rawSceneRk.connectors.length < Math.floor(bestScene.connectors.length * 0.55);
      const droppedTooManyArrows =
        prevArrows >= 2 && nextArrows < Math.floor(prevArrows * 0.65);
      const droppedTooManyPatches =
        bestScene.imagePatches.length >= 2 &&
        rawSceneRk.imagePatches.length < Math.floor(bestScene.imagePatches.length * 0.5);
      if (
        nextTotal < Math.max(1, Math.floor(prevTotal * 0.55)) ||
        droppedTooManyConnectors ||
        droppedTooManyArrows ||
        droppedTooManyPatches
      ) {
        callbacks.onLog?.(
          `第 ${rNum} 轮返回元素/箭头严重缺失（节点 ${nextTotal}/${prevTotal} · 连线 ${rawSceneRk.connectors.length}/${bestScene.connectors.length} · 箭头 ${nextArrows}/${prevArrows}），保留第 ${bestRound} 轮最优结果。`
        );
        break;
      }

      const calRk = await calibrateAndCropScene(rawSceneRk, rkDir);
      callbacks.onStage?.(
        `round${rNum}_render`,
        `第 ${rNum}/${maxRounds} 轮 · 调用 ${skillName} 重新渲染并复测相似度...`
      );

      const nextRender = await renderWithSkill(
        calRk.scene,
        calRk.patchDataUrls,
        rNum,
        false,
        rNum < maxRounds
      );
      const nextDiff = nextRender.pngPath
        ? await compareRenderWithOriginal(nextRender.pngPath, rkDir)
        : { similarityPct: bestSimilarity, worstRegions: [], compareBase64: null };

      roundsDone = rNum;
      callbacks.onLog?.(
        `第 ${rNum} 轮实拍相似度：${nextDiff.similarityPct.toFixed(1)}%（上轮 ${bestSimilarity.toFixed(1)}%）`
      );

      if (nextDiff.similarityPct >= bestSimilarity - 0.8) {
        bestScene = calRk.scene;
        bestPatches = calRk.patchDataUrls;
        bestRender = nextRender;
        bestSimilarity = nextDiff.similarityPct;
        bestRound = rNum;
        currentRender = nextRender;
        currentDiff = nextDiff;
        callbacks.onPreview?.({
          round: rNum,
          scene: calRk.scene,
          renderedPngDataUrl: nextRender.pngDataUrl,
          visioSvg: nextRender.visioSvg,
          similarityPct: nextDiff.similarityPct,
          report: nextRender.report,
        });
      } else {
        callbacks.onLog?.(
          `第 ${rNum} 轮相似度略降，自动锁定第 ${bestRound} 轮最优版本（${bestSimilarity.toFixed(1)}%）。`
        );
        break;
      }
    } catch (rkErr) {
      throwIfAborted();
      callbacks.onLog?.(
        `第 ${rNum} 轮自检跳过（保留第 ${bestRound} 轮最优结果）：${
          rkErr instanceof Error ? rkErr.message : String(rkErr)
        }`
      );
      break;
    }
  }

  throwIfAborted();

  // Open the already-built winning file directly on desktop (never re-run COM or crash a completed job!)
  let openedOnDesktop = Boolean(bestRender.report.openedOnDesktop);
  if (openDesktop && !openedOnDesktop && bestRender.savedPath) {
    callbacks.onStage?.(
      "open_desktop",
      `正在电脑桌面打开最终 1:1 可编辑 ${target === "ppt" ? "PowerPoint" : "Visio"} 文件（最优第 ${bestRound} 轮 · 相似度 ${bestSimilarity.toFixed(1)}%）...`
    );
    openedOnDesktop = await openFileOnDesktop(bestRender.savedPath);
    if (!openedOnDesktop) {
      callbacks.onLog?.("桌面自动拉起未成功，您可直接点击下载或本地打开已生成的源文件。");
    }
  }

  const fileExt = target === "ppt" ? ".pptx" : ".vsdx";
  const fileName = `SciFig_${slug}_${target === "ppt" ? "SciIllustrator" : "Visiomaster"}${fileExt}`;

  return {
    mode: "streaming_api",
    target,
    skill: target === "ppt" ? "scientific-illustrator" : "Visiomaster",
    fileName,
    fileBase64: bestRender.fileBuf.toString("base64"),
    scene: bestScene,
    patchDataUrls: bestPatches,
    renderedPngDataUrl: bestRender.pngDataUrl,
    visioSvg: bestRender.visioSvg,
    similarityPct: bestSimilarity,
    report: bestRender.report,
    rounds: roundsDone,
    bestRound,
    openedOnDesktop,
    savedPath: bestRender.savedPath,
  };
}

// ============================================================================
// Persistent Detached Background Job Manager (Survives Modal Close & Reload!)
// ============================================================================

interface GlobalJobStoreState {
  jobs: Map<string, InternalJobRecord>;
  hydrated: boolean;
  persistTimer: ReturnType<typeof setTimeout> | null;
}

const globalForJobs = globalThis as unknown as {
  __scifigReconstructJobStore?: GlobalJobStoreState;
};

function getStore(): GlobalJobStoreState {
  if (!globalForJobs.__scifigReconstructJobStore) {
    globalForJobs.__scifigReconstructJobStore = {
      jobs: new Map<string, InternalJobRecord>(),
      hydrated: false,
      persistTimer: null,
    };
  }
  return globalForJobs.__scifigReconstructJobStore;
}

function getJobsIndexPath(): string {
  return path.join(resolveRepoRoot(), "exports", "skill_runs", "_jobs_index.json");
}

function stripHeavyFields(snap: ReconstructJobSnapshot): ReconstructJobSnapshot {
  return {
    ...snap,
    renderedPreviewPng: null,
  };
}

function schedulePersistIndex(): void {
  const store = getStore();
  if (store.persistTimer) return;
  store.persistTimer = setTimeout(async () => {
    store.persistTimer = null;
    try {
      const idxPath = getJobsIndexPath();
      await fs.mkdir(path.dirname(idxPath), { recursive: true });
      const list = Array.from(store.jobs.values())
        .map((r) => stripHeavyFields(r.snapshot))
        .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
        .slice(0, MAX_RETAINED_JOBS);
      await fs.writeFile(idxPath, JSON.stringify(list, null, 2), "utf8");
    } catch {
      // non-fatal
    }
  }, 600);
}

export async function ensureJobsHydrated(): Promise<void> {
  const store = getStore();
  if (store.hydrated) return;
  store.hydrated = true;

  try {
    const idxPath = getJobsIndexPath();
    if (!(await fileExists(idxPath))) return;
    const raw = JSON.parse(await fs.readFile(idxPath, "utf8")) as ReconstructJobSnapshot[];
    if (!Array.isArray(raw)) return;

    for (const item of raw.slice(0, MAX_RETAINED_JOBS)) {
      if (!item?.jobId || store.jobs.has(item.jobId)) continue;
      // If server restarted while a job was running, mark it interrupted cleanly
      const recovered: ReconstructJobSnapshot =
        item.status === "running"
          ? {
              ...item,
              status: "error",
              error: "服务曾重启，该后台任务已中断，请重新发起。",
              updatedAt: new Date().toISOString(),
              finishedAt: new Date().toISOString(),
            }
          : item;
      store.jobs.set(item.jobId, {
        snapshot: recovered,
        abortController: new AbortController(),
        listeners: new Set(),
      });
    }
  } catch {
    // ignore corrupt index
  }
}

function emitJobPacket(rec: InternalJobRecord, packet: JobEventPacket): void {
  rec.listeners.forEach((fn) => {
    try {
      fn(packet);
    } catch {
      // ignore listener error
    }
  });
}

function pruneOldJobs(): void {
  const store = getStore();
  if (store.jobs.size <= MAX_RETAINED_JOBS) return;
  const sorted = Array.from(store.jobs.entries()).sort((a, b) =>
    b[1].snapshot.createdAt.localeCompare(a[1].snapshot.createdAt)
  );
  for (const [id, rec] of sorted.slice(MAX_RETAINED_JOBS)) {
    if (rec.snapshot.status !== "running") {
      store.jobs.delete(id);
    }
  }
}

export async function createBackgroundJob(
  body: ReconstructRequestInput
): Promise<ReconstructJobSnapshot> {
  await ensureJobsHydrated();

  const jobId = `job_${Date.now().toString(36)}_${crypto.randomBytes(4).toString("hex")}`;
  const now = new Date().toISOString();
  const mode = body.mode === "local_agent" ? "local_agent" : "streaming_api";
  const target = body.target === "ppt" ? "ppt" : "visio";

  const snapshot: ReconstructJobSnapshot = {
    jobId,
    figureId: body.figureId || null,
    figureTitle: (body.figureTitle || body.title || "SciFig 1:1 Replica").trim(),
    figureVenue: body.figureVenue || null,
    thumbUrl: body.thumbUrl || null,
    mode,
    target,
    status: "running",
    stageKey: "queued",
    stageMsg:
      target === "ppt"
        ? "第 1 轮 · 启动 Scientific Illustrator 后台复刻..."
        : "第 1 轮 · 启动 Visiomaster 后台复刻...",
    logs: [],
    similarityPct: null,
    renderedPreviewPng: null,
    fileName: null,
    savedPath: null,
    downloadUrl: null,
    openedOnDesktop: false,
    rounds: null,
    bestRound: null,
    error: null,
    errorCode: null,
    createdAt: now,
    updatedAt: now,
    finishedAt: null,
  };

  const rec: InternalJobRecord = {
    snapshot,
    abortController: new AbortController(),
    listeners: new Set(),
  };

  const store = getStore();
  store.jobs.set(jobId, rec);
  pruneOldJobs();
  schedulePersistIndex();

  // Launch detached from any HTTP request lifecycle!
  void (async () => {
    try {
      const doneRes = await executeReconstructPipeline(
        body,
        rec.abortController.signal,
        {
          onStage: (stage, message) => {
            if (rec.snapshot.status !== "running") return;
            rec.snapshot.stageKey = stage;
            rec.snapshot.stageMsg = message;
            rec.snapshot.updatedAt = new Date().toISOString();
            emitJobPacket(rec, { event: "stage", data: { stage, message } });
            schedulePersistIndex();
          },
          onLog: (text) => {
            if (rec.snapshot.status !== "running") return;
            rec.snapshot.logs = [...rec.snapshot.logs.slice(-(MAX_LOGS_PER_JOB - 1)), text];
            rec.snapshot.updatedAt = new Date().toISOString();
            emitJobPacket(rec, { event: "log", data: { text } });
          },
          onPreview: (pv) => {
            if (rec.snapshot.status !== "running") return;
            if (pv.renderedPngDataUrl) {
              rec.snapshot.renderedPreviewPng = pv.renderedPngDataUrl;
            }
            if (typeof pv.similarityPct === "number" && pv.similarityPct > 0) {
              rec.snapshot.similarityPct = pv.similarityPct;
            }
            rec.snapshot.updatedAt = new Date().toISOString();
            emitJobPacket(rec, {
              event: "preview",
              data: {
                round: pv.round,
                renderedPngDataUrl: pv.renderedPngDataUrl ?? null,
                similarityPct: pv.similarityPct,
              },
            });
          },
        }
      );

      if (rec.abortController.signal.aborted) {
        return;
      }

      const doneAt = new Date().toISOString();
      rec.snapshot.status = "done";
      rec.snapshot.stageKey = "done";
      rec.snapshot.stageMsg = "1:1 复刻已完成";
      rec.snapshot.fileName = doneRes.fileName;
      rec.snapshot.savedPath = doneRes.savedPath;
      rec.snapshot.downloadUrl = `/api/skill-reconstruct/jobs/${encodeURIComponent(jobId)}/download`;
      rec.snapshot.openedOnDesktop = doneRes.openedOnDesktop;
      rec.snapshot.rounds = doneRes.rounds ?? null;
      rec.snapshot.bestRound = doneRes.bestRound ?? null;
      if (doneRes.renderedPngDataUrl) {
        rec.snapshot.renderedPreviewPng = doneRes.renderedPngDataUrl;
      }
      if (typeof doneRes.similarityPct === "number" && doneRes.similarityPct > 0) {
        rec.snapshot.similarityPct = doneRes.similarityPct;
      }
      rec.snapshot.updatedAt = doneAt;
      rec.snapshot.finishedAt = doneAt;

      emitJobPacket(rec, {
        event: "done",
        data: { snapshot: rec.snapshot },
      });
      schedulePersistIndex();
    } catch (err) {
      const endAt = new Date().toISOString();
      const isAbort =
        rec.abortController.signal.aborted ||
        (err instanceof Error && err.name === "AbortError");
      if (isAbort) {
        rec.snapshot.status = "cancelled";
        rec.snapshot.stageKey = "cancelled";
        rec.snapshot.stageMsg = "已取消复刻任务";
        rec.snapshot.updatedAt = endAt;
        rec.snapshot.finishedAt = endAt;
        emitJobPacket(rec, {
          event: "cancelled",
          data: { snapshot: rec.snapshot },
        });
      } else {
        const msg = (err instanceof Error ? err.message : String(err)).replace(
          /^UPSTREAM_TIMEOUT:\s*/,
          ""
        );
        const code = err instanceof CodedReconstructError ? err.code || null : null;
        rec.snapshot.status = "error";
        rec.snapshot.stageKey = "error";
        rec.snapshot.stageMsg = "复刻执行失败";
        rec.snapshot.error = msg;
        rec.snapshot.errorCode = code;
        rec.snapshot.updatedAt = endAt;
        rec.snapshot.finishedAt = endAt;
        emitJobPacket(rec, {
          event: "error",
          data: { error: msg, code, snapshot: rec.snapshot },
        });
      }
      schedulePersistIndex();
    }
  })();

  return { ...snapshot };
}

export async function listBackgroundJobs(
  includePreview = false
): Promise<ReconstructJobSnapshot[]> {
  await ensureJobsHydrated();
  const store = getStore();
  return Array.from(store.jobs.values())
    .map((r) => (includePreview ? { ...r.snapshot } : stripHeavyFields(r.snapshot)))
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

export async function getBackgroundJob(
  jobId: string,
  includePreview = true
): Promise<ReconstructJobSnapshot | null> {
  await ensureJobsHydrated();
  const rec = getStore().jobs.get(jobId);
  if (!rec) return null;
  return includePreview ? { ...rec.snapshot } : stripHeavyFields(rec.snapshot);
}

export async function subscribeBackgroundJob(
  jobId: string,
  listener: (packet: JobEventPacket) => void
): Promise<{ snapshot: ReconstructJobSnapshot; unsubscribe: () => void } | null> {
  await ensureJobsHydrated();
  const rec = getStore().jobs.get(jobId);
  if (!rec) return null;
  rec.listeners.add(listener);
  return {
    snapshot: { ...rec.snapshot },
    unsubscribe: () => {
      rec.listeners.delete(listener);
    },
  };
}

export async function cancelOrDeleteBackgroundJob(
  jobId: string
): Promise<{ action: "cancelled" | "removed" | "not_found"; snapshot?: ReconstructJobSnapshot }> {
  await ensureJobsHydrated();
  const store = getStore();
  const rec = store.jobs.get(jobId);
  if (!rec) return { action: "not_found" };

  if (rec.snapshot.status === "running") {
    const endAt = new Date().toISOString();
    rec.snapshot.status = "cancelled";
    rec.snapshot.stageKey = "cancelled";
    rec.snapshot.stageMsg = "已取消复刻任务";
    rec.snapshot.updatedAt = endAt;
    rec.snapshot.finishedAt = endAt;
    rec.abortController.abort();
    emitJobPacket(rec, {
      event: "cancelled",
      data: { snapshot: rec.snapshot },
    });
    schedulePersistIndex();
    return { action: "cancelled", snapshot: { ...rec.snapshot } };
  }

  store.jobs.delete(jobId);
  schedulePersistIndex();
  return { action: "removed" };
}

export async function resolveJobDownloadFile(
  jobId: string
): Promise<{ filePath: string; fileName: string; target: "visio" | "ppt" } | null> {
  await ensureJobsHydrated();
  const rec = getStore().jobs.get(jobId);
  if (!rec || !rec.snapshot.savedPath || !rec.snapshot.fileName) return null;

  const allowedRoot = path.resolve(resolveRepoRoot(), "exports", "skill_runs");
  const resolved = path.resolve(rec.snapshot.savedPath);
  if (!resolved.startsWith(allowedRoot + path.sep)) {
    return null;
  }
  if (!(await fileExists(resolved))) return null;

  return {
    filePath: resolved,
    fileName: rec.snapshot.fileName,
    target: rec.snapshot.target,
  };
}
