"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  Check,
  Columns2,
  Crop,
  FileCode2,
  FileDown,
  FileText,
  FileUp,
  Grid,
  Image as ImageIcon,
  Layers,
  Loader2,
  Palette,
  RotateCcw,
  Settings2,
  Sparkles,
  Wand2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type { FigureItem } from "@/lib/types";
import type { ReconstructedScene } from "@/app/api/pptx-reconstruct/route";
import {
  DEFAULT_VLM_CONFIG,
  loadSavedVlmConfig,
  reconstructCustomImageDataUrl,
  saveVlmConfig,
  type PreparedReconstruction,
  type VlmClientConfig,
} from "@/lib/scene-reconstruct";
import {
  ACADEMIC_PALETTE_PRESETS,
  DEMO_STUDIO_SCENES,
  SAMPLE_PAPER_INPUTS,
  exportStudioPptx,
  exportStudioSvg,
  exportStudioVisio,
  extractClientPalette5,
  renderSceneToSvgString,
  rethemeScenePalette,
  type StudioDiagramRole,
} from "@/lib/studio-engine";
import {
  runDualModeSkillReconstruct,
  type ManualPatchBox,
  type SkillReconstructMode,
} from "@/lib/skill-stream-client";
import { PatchRegionSelector } from "./PatchRegionSelector";
import { formatVenue, useLocale } from "@/lib/i18n";

interface ExtractedPdfFigure {
  id: string;
  page: number;
  label: string;
  caption: string;
  kind?: "result" | "diagram";
  width: number;
  height: number;
  dataUrl: string;
}

export function StudioClient({
  initialFigures,
  hydrateFromSeed = false,
}: {
  initialFigures: FigureItem[];
  hydrateFromSeed?: boolean;
}) {
  const { locale } = useLocale();
  const isEn = locale === "en";
  const searchParams = useSearchParams();

  const initialModeParam = searchParams.get("mode");
  const initialRefParam = searchParams.get("ref");

  const [allFigures, setAllFigures] = useState<FigureItem[]>(initialFigures);

  useEffect(() => {
    if (!hydrateFromSeed) return;
    let cancelled = false;
    fetch("/seed/catalog.json")
      .then((r) => (r.ok ? r.json() : null))
      .then((rows: FigureItem[] | null) => {
        if (!cancelled && Array.isArray(rows) && rows.length > 0) {
          setAllFigures(rows);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [hydrateFromSeed]);

  const [studioMode, setStudioMode] = useState<"reconstruct" | "generate">(
    initialModeParam === "reconstruct" ? "reconstruct" : "generate"
  );

  // API Configuration
  const [vlmConfig, setVlmConfig] = useState<VlmClientConfig>(DEFAULT_VLM_CONFIG);
  const [showApiConfig, setShowApiConfig] = useState(false);

  useEffect(() => {
    setVlmConfig(loadSavedVlmConfig());
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setShowApiConfig(false);
        setShowRefPicker(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const updateConfig = (patch: Partial<VlmClientConfig>) => {
    setVlmConfig((prev) => {
      const next = { ...prev, ...patch };
      saveVlmConfig(next);
      return next;
    });
  };

  // Gallery Style Reference
  const [refFigureId, setRefFigureId] = useState<string | null>(initialRefParam);
  const [showRefPicker, setShowRefPicker] = useState(false);
  const [refFilterCat, setRefFilterCat] = useState<
    "all" | "math_modeling" | "journal" | "conference"
  >("all");

  const refFigure = useMemo(
    () => (refFigureId ? allFigures.find((f) => f.id === refFigureId) || null : null),
    [allFigures, refFigureId]
  );

  // Workflow 1: 1:1 Image / PDF Reconstructor
  const [uploadedImageDataUrl, setUploadedImageDataUrl] = useState<string | null>(null);
  const [uploadedTitle, setUploadedTitle] = useState<string>("Uploaded Academic Figure");
  const [pdfFigures, setPdfFigures] = useState<ExtractedPdfFigure[]>([]);
  const [selectedPdfFigId, setSelectedPdfFigId] = useState<string | null>(null);
  const [pdfParsing, setPdfParsing] = useState(false);
  const [reconstructing, setReconstructing] = useState(false);
  const [reconstructingTarget, setReconstructingTarget] = useState<
    "preview" | "visio" | "ppt" | null
  >(null);
  const [reconstructStage, setReconstructStage] = useState<"parse" | "skill" | null>(
    null
  );
  const [skillExecMode, setSkillExecMode] =
    useState<SkillReconstructMode>("streaming_api");
  const [openDesktopWindow, setOpenDesktopWindow] = useState<boolean>(true);
  const [enableVisualReview, setEnableVisualReview] = useState<boolean>(true);
  const [streamStageMsg, setStreamStageMsg] = useState<string | null>(null);
  const [streamLogs, setStreamLogs] = useState<string[]>([]);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [desktopRenderedPng, setDesktopRenderedPng] = useState<string | null>(null);
  const [cropPatchMode, setCropPatchMode] = useState<boolean>(false);
  const [manualPatches, setManualPatches] = useState<ManualPatchBox[]>([]);
  const streamAbortRef = useRef<AbortController | null>(null);
  const [reconstructedForUrl, setReconstructedForUrl] = useState<string | null>(null);
  const [visioRenderedSvg, setVisioRenderedSvg] = useState<string | null>(null);
  const imgOrPdfInputRef = useRef<HTMLInputElement | null>(null);

  // Workflow 2: Paper-to-Figure Designer
  const [diagramRole, setDiagramRole] = useState<StudioDiagramRole>("motivation");
  const [topology, setTopology] = useState<string>("auto-adaptive");
  const [fontStyle, setFontStyle] = useState<"serif" | "sans">("serif");
  const [diagramLang, setDiagramLang] = useState<"en" | "zh">("en");
  const [paperTitle, setPaperTitle] = useState<string>(
    SAMPLE_PAPER_INPUTS.motivation.title
  );
  const [paperText, setPaperText] = useState<string>(
    SAMPLE_PAPER_INPUTS.motivation.abstractAndMethod
  );
  const [designHint, setDesignHint] = useState<string>("");
  const [refineInput, setRefineInput] = useState<string>("");
  const [refiningScene, setRefiningScene] = useState<boolean>(false);
  const [designRationale, setDesignRationale] = useState<string>("");
  const [layoutArchetype, setLayoutArchetype] = useState<string>("");
  const [generatingScene, setGeneratingScene] = useState(false);
  const [hasCustomGenerated, setHasCustomGenerated] = useState(false);
  const [embeddedFigIds, setEmbeddedFigIds] = useState<string[]>([]);
  const paperDocInputRef = useRef<HTMLInputElement | null>(null);
  const extraSubfigInputRef = useRef<HTMLInputElement | null>(null);

  // Active Vector Scene & Palette
  const [basePrep, setBasePrep] = useState<PreparedReconstruction>(() => ({
    scene: DEMO_STUDIO_SCENES.motivation.scene,
    canvasW: 1600,
    canvasH: 900,
    fullImageDataUrl: "",
    patchDataUrls: [],
    slideW: 13.333,
    slideH: 7.5,
  }));

  const [activeHexes, setActiveHexes] = useState<string[]>(
    ACADEMIC_PALETTE_PRESETS[0].hexes
  );
  const [activePresetId, setActivePresetId] = useState<string>("original");
  const [liveFontOverride, setLiveFontOverride] = useState<"keep" | "serif" | "sans">("keep");

  const [canvasViewMode, setCanvasViewMode] = useState<"vector" | "original" | "split">("vector");
  const [dotGrid, setDotGrid] = useState(true);
  const [zoom, setZoom] = useState(100);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [exportingFmt, setExportingFmt] = useState<"visio" | "ppt" | "svg" | null>(null);

  const notify = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => setToast((prev) => (prev === msg ? null : prev)), 2500);
  }, []);

  // Sync URL ?ref=<id> figure's palette & role
  useEffect(() => {
    if (!refFigure) return;
    const hexes = refFigure.color_palette.map((c) => c.hex);
    if (hexes.length >= 3) {
      setActiveHexes(hexes);
      setActivePresetId(`ref:${refFigure.id}`);
    }
    if (refFigure.figure_type === "motivation") {
      setDiagramRole("motivation");
    } else if (refFigure.figure_type === "flowchart") {
      setDiagramRole("flowchart");
    } else if (refFigure.figure_type === "architecture") {
      setDiagramRole("architecture");
    }
  }, [refFigure]);

  const handleSelectRole = (role: StudioDiagramRole) => {
    setDiagramRole(role);
    if (!hasCustomGenerated && !uploadedImageDataUrl) {
      setBasePrep({
        scene: DEMO_STUDIO_SCENES[role].scene,
        canvasW: 1600,
        canvasH: 900,
        fullImageDataUrl: "",
        patchDataUrls: [],
        slideW: 13.333,
        slideH: 7.5,
      });
      setPaperTitle(SAMPLE_PAPER_INPUTS[role].title);
      setPaperText(SAMPLE_PAPER_INPUTS[role].abstractAndMethod);
    }
  };

  // Compute live-rethemed scene in 0ms
  const displayPrep = useMemo<PreparedReconstruction>(() => {
    if (activePresetId === "original" && liveFontOverride === "keep") {
      return basePrep;
    }
    if (activePresetId === "original") {
      return {
        ...basePrep,
        scene: {
          ...basePrep.scene,
          texts: basePrep.scene.texts.map((t) => {
            const hasCjk = /[\u4e00-\u9fff]/.test(t.text);
            if (
              liveFontOverride !== "keep" &&
              t.fontFamily !== "math" &&
              t.fontFamily !== "mono" &&
              !hasCjk
            ) {
              return { ...t, fontFamily: liveFontOverride };
            }
            return t;
          }),
        },
      };
    }

    const themed = rethemeScenePalette(
      basePrep.scene,
      activeHexes,
      liveFontOverride
    );
    return {
      ...basePrep,
      fullImageDataUrl: uploadedImageDataUrl ? basePrep.fullImageDataUrl : "",
      scene: themed,
    };
  }, [basePrep, activePresetId, activeHexes, liveFontOverride, uploadedImageDataUrl]);

  const liveSvgString = useMemo(
    () =>
      renderSceneToSvgString(
        displayPrep.scene,
        displayPrep.patchDataUrls,
        displayPrep.slideW,
        displayPrep.slideH
      ),
    [displayPrep]
  );

  // Image / PDF Handlers
  const loadTargetImageDataUrl = useCallback(
    async (dataUrl: string, labelTitle: string) => {
      setUploadedImageDataUrl(dataUrl);
      setUploadedTitle(labelTitle);
      setReconstructedForUrl(null);
      setVisioRenderedSvg(null);
      setDesktopRenderedPng(null);
      setCropPatchMode(false);
      setManualPatches([]);
      setStreamLogs([]);
      setStreamStageMsg(null);
      setErrorCode(null);
      setErrorMsg(null);
      setCanvasViewMode("original");
      const swatches = await extractClientPalette5(dataUrl);
      setActiveHexes(swatches.map((s) => s.hex));
      setActivePresetId("original");
    },
    []
  );

  const handleParsePdfFile = useCallback(
    async (file: File, targetMode: "reconstruct" | "generate") => {
      setPdfParsing(true);
      setErrorMsg(null);
      try {
        const fd = new FormData();
        fd.append("file", file);
        const res = await fetch("/api/pdf-parse", {
          method: "POST",
          body: fd,
        });
        const data = (await res.json()) as {
          title?: string;
          pageCount?: number;
          extractedText?: string;
          figures?: ExtractedPdfFigure[];
          error?: string;
        };
        if (!res.ok || data.error) {
          throw new Error(data.error || `HTTP ${res.status}`);
        }

        if (data.title) {
          setPaperTitle(data.title);
          setUploadedTitle(data.title);
        }
        if (data.extractedText) {
          setPaperText(data.extractedText);
        }

        const figs = data.figures || [];
        setPdfFigures(figs);

        // Auto-preselect 1 detected experimental result figure for embedding in generate mode
        const firstResFig = figs.find((f) => f.kind === "result") || null;
        setEmbeddedFigIds(firstResFig ? [firstResFig.id] : []);

        if (targetMode === "reconstruct") {
          if (figs.length > 0) {
            setSelectedPdfFigId(figs[0].id);
            await loadTargetImageDataUrl(
              figs[0].dataUrl,
              `${data.title || file.name} - ${figs[0].label}`
            );
            notify(
              isEn
                ? `Extracted ${figs.length} figures from PDF`
                : `已提取 ${figs.length} 张论文配图`
            );
          } else {
            setStudioMode("generate");
            notify(
              isEn
                ? "Extracted PDF text — ready to generate diagram"
                : "已提取论文全文，可直接生成配图"
            );
          }
        } else {
          notify(
            isEn
              ? `Loaded PDF (${data.pageCount ?? 1} pages, ${figs.length} figures)`
              : `已读取 PDF 全文与 ${figs.length} 张论文配图`
          );
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : String(err));
      } finally {
        setPdfParsing(false);
      }
    },
    [isEn, loadTargetImageDataUrl, notify]
  );

  const handleReconstructFileSelect = async (file: File) => {
    if (file.name.toLowerCase().endsWith(".pdf") || file.type === "application/pdf") {
      await handleParsePdfFile(file, "reconstruct");
      return;
    }
    if (!file.type.startsWith("image/")) {
      setErrorMsg(isEn ? "Please upload an image or PDF" : "请上传图片或 PDF 文件");
      return;
    }
    const reader = new FileReader();
    reader.onload = async () => {
      if (typeof reader.result === "string") {
        setPdfFigures([]);
        setSelectedPdfFigId(null);
        await loadTargetImageDataUrl(
          reader.result,
          file.name.replace(/\.[^.]+$/, "")
        );
      }
    };
    reader.readAsDataURL(file);
  };

  const handlePaperDocUpload = async (file: File) => {
    if (file.name.toLowerCase().endsWith(".pdf") || file.type === "application/pdf") {
      await handleParsePdfFile(file, "generate");
      return;
    }
    const txt = (await file.text()).trim();
    if (txt.length > 0) {
      setPaperTitle(file.name.replace(/\.[^.]+$/, ""));
      setPaperText(txt.slice(0, 16000));
      notify(isEn ? `Loaded ${file.name}` : `已载入 ${file.name}`);
    }
  };

  // Global Ctrl+V screenshot paste
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      for (const item of items) {
        if (item.type.startsWith("image/")) {
          const blob = item.getAsFile();
          if (!blob) continue;
          setStudioMode("reconstruct");
          const reader = new FileReader();
          reader.onload = () => {
            if (typeof reader.result === "string") {
              setPdfFigures([]);
              setSelectedPdfFigId(null);
              loadTargetImageDataUrl(reader.result, "Pasted Figure");
              notify(isEn ? "Screenshot pasted" : "已粘贴截图");
            }
          };
          reader.readAsDataURL(blob);
          break;
        }
      }
    };
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [isEn, loadTargetImageDataUrl, notify]);

  const handleCancelReconstruct = () => {
    streamAbortRef.current?.abort();
    streamAbortRef.current = null;
    setReconstructing(false);
    setReconstructingTarget(null);
    setReconstructStage(null);
    setStreamStageMsg(null);
    notify(isEn ? "Reconstruction cancelled" : "已中止当前复刻任务");
  };

  const handleRunReconstruct = async (
    targetSkill: "preview" | "visio" | "ppt" = "preview",
    overrideMode?: SkillReconstructMode
  ) => {
    if (!uploadedImageDataUrl) {
      setErrorMsg(
        isEn
          ? "Upload an image / PDF or press Ctrl+V first."
          : "请先上传图片 / PDF 或按 Ctrl+V 粘贴截图。"
      );
      return;
    }

    const activeMode = overrideMode || skillExecMode;
    const alreadyReconstructed =
      reconstructedForUrl === uploadedImageDataUrl &&
      basePrep.fullImageDataUrl === uploadedImageDataUrl;

    // Preview-only mode OR already-reconstructed quick re-export with custom palette
    if (targetSkill === "preview") {
      if (!vlmConfig.apiKey.trim()) {
        setShowApiConfig(true);
        setErrorMsg(
          isEn
            ? "Please enter your Multimodal API Key above first."
            : "请先填入多模态视觉 API Key（如 Qwen-VL / GPT-4o / Gemini）。"
        );
        return;
      }
      setReconstructing(true);
      setReconstructingTarget("preview");
      setReconstructStage("parse");
      setErrorMsg(null);
      setErrorCode(null);
      try {
        const prep = await reconstructCustomImageDataUrl(
          uploadedImageDataUrl,
          uploadedTitle,
          vlmConfig
        );
        setBasePrep(prep);
        setReconstructedForUrl(uploadedImageDataUrl);
        setVisioRenderedSvg(null);
        setDesktopRenderedPng(null);
        setActivePresetId("original");
        setLiveFontOverride("keep");
        setCanvasViewMode("split");
        notify(isEn ? "1:1 Vector ready!" : "1:1 矢量拆解完成！");
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : String(err));
      } finally {
        setReconstructing(false);
        setReconstructingTarget(null);
        setReconstructStage(null);
      }
      return;
    }

    // Full Dual-Mode SSE Streaming 1:1 Skill Reconstruction (Visio or PPT)
    if (activeMode === "streaming_api" && !vlmConfig.apiKey.trim()) {
      setShowApiConfig(true);
      setErrorMsg(
        isEn
          ? "Please enter your Multimodal API Key above first."
          : "请先在上方「AI 配置」填入多模态视觉 API Key，或切换为「本机 Skill 控屏」。"
      );
      return;
    }

    // If user already reconstructed and customized palette/font in streaming_api mode without visual review override,
    // allow running full desktop skill stream directly on the uploaded image for true 1:1 fidelity
    const ac = new AbortController();
    streamAbortRef.current = ac;
    setReconstructing(true);
    setReconstructingTarget(targetSkill);
    setReconstructStage("parse");
    setErrorMsg(null);
    setErrorCode(null);
    setStreamLogs([]);
    setStreamStageMsg(
      activeMode === "local_agent"
        ? isEn
          ? "Launching local Claude Code Skill agent..."
          : "正在拉起本机 Claude Code Skill 控屏引擎..."
        : isEn
          ? "Starting streaming 1:1 visual reconstruction..."
          : "正在启动流式 1:1 视觉拆解与自检..."
    );

    try {
      const result = await runDualModeSkillReconstruct({
        mode: activeMode,
        target: targetSkill,
        title: uploadedTitle,
        imageDataUrl: uploadedImageDataUrl,
        openDesktop: openDesktopWindow,
        enableVisualReview: activeMode === "streaming_api" && enableVisualReview,
        manualPatches,
        vlmConfig,
        signal: ac.signal,
        onStage: (msg, stageKey) => {
          setStreamStageMsg(msg);
          if (stageKey.includes("render") || stageKey.includes("agent_tool")) {
            setReconstructStage("skill");
          }
        },
        onLog: (line) => {
          setStreamLogs((prev) => [...prev.slice(-14), line]);
        },
        onPreview: (pv) => {
          if (pv.scene) {
            setBasePrep((prev) => ({
              ...prev,
              scene: pv.scene!,
              fullImageDataUrl: uploadedImageDataUrl,
            }));
            setReconstructedForUrl(uploadedImageDataUrl);
          }
          if (pv.renderedPngDataUrl) {
            setDesktopRenderedPng(pv.renderedPngDataUrl);
            setCanvasViewMode("split");
          }
          if (pv.visioSvg) {
            setVisioRenderedSvg(pv.visioSvg);
          }
        },
      });

      if (result.scene) {
        setBasePrep({
          scene: result.scene,
          canvasW: result.canvasW,
          canvasH: result.canvasH,
          fullImageDataUrl: uploadedImageDataUrl,
          patchDataUrls: result.patchDataUrls || [],
          slideW: result.slideW,
          slideH: result.slideH,
        });
        setReconstructedForUrl(uploadedImageDataUrl);
        setActivePresetId("original");
        setLiveFontOverride("keep");
      }
      if (result.renderedPngDataUrl) {
        setDesktopRenderedPng(result.renderedPngDataUrl);
      }
      if (result.visioSvg) {
        setVisioRenderedSvg(result.visioSvg);
      }
      setCanvasViewMode("split");

      const engineLabel =
        targetSkill === "ppt" ? "Scientific Illustrator" : "Visiomaster";
      const simSuffix =
        typeof result.similarityPct === "number" && result.similarityPct > 0
          ? ` · ${result.similarityPct.toFixed(1)}%`
          : "";
      const desktopSuffix = result.openedOnDesktop
        ? isEn
          ? " · Opened on Desktop"
          : " · 已在电脑窗口打开"
        : "";
      const roundSuffix =
        result.rounds && result.rounds >= 2
          ? isEn
            ? ` · ${result.rounds}-Round Checked`
            : ` · ${result.rounds} 轮视觉纠偏`
          : "";
      notify(
        isEn
          ? `${engineLabel} saved ${result.fileName}${roundSuffix}${simSuffix}${desktopSuffix}`
          : `${engineLabel} 已生成 ${result.fileName}${roundSuffix}${simSuffix}${desktopSuffix}`
      );
      setStreamStageMsg(null);
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") return;
      const e = err as Error & { code?: string };
      setErrorMsg(e.message || String(err));
      setErrorCode(e.code || null);
      setStreamStageMsg(null);
      if (alreadyReconstructed) {
        // keep prior vector preview intact
      }
    } finally {
      if (streamAbortRef.current === ac) streamAbortRef.current = null;
      setReconstructing(false);
      setReconstructingTarget(null);
      setReconstructStage(null);
    }
  };

  const handleRunPaperToFigure = async (refinePromptOverride?: string) => {
    const activeRefine =
      typeof refinePromptOverride === "string"
        ? refinePromptOverride.trim()
        : "";
    const isRefine = activeRefine.length > 0;

    if (!isRefine && paperText.trim().length < 20) {
      setErrorMsg(
        isEn
          ? "Please upload a paper or enter abstract & method text."
          : "请上传论文文件或输入摘要与方法内容。"
      );
      return;
    }
    if (!vlmConfig.apiKey.trim()) {
      setShowApiConfig(true);
      setErrorMsg(
        isEn
          ? "Enter your API Key above to generate from your paper."
          : "请先在上方「AI 配置」填入 API Key（支持 Qwen / DeepSeek / GPT-4o / Gemini）。"
      );
      return;
    }

    if (isRefine) setRefiningScene(true);
    else setGeneratingScene(true);
    setErrorMsg(null);
    try {
      const referenceSummary = refFigure
        ? [
            `${refFigure.venue} ${refFigure.venue_year} (${refFigure.award_or_track || refFigure.figure_type})`,
            `layout=${refFigure.layout_topology}`,
            `styles=${refFigure.visual_styles.join(", ")}`,
            refFigure.summary_zh ? `summary=${refFigure.summary_zh.slice(0, 120)}` : "",
            refFigure.design_takeaways?.length
              ? `takeaways=${refFigure.design_takeaways.slice(0, 3).join("; ")}`
              : "",
          ]
            .filter(Boolean)
            .join(" | ")
        : undefined;

      const selectedEmbedded = embeddedFigIds
        .map((id) => pdfFigures.find((f) => f.id === id))
        .filter((f): f is ExtractedPdfFigure => Boolean(f))
        .slice(0, 2);

      const embeddedFigures = selectedEmbedded.map((f, index) => ({
        index,
        label: f.label,
        caption: f.caption,
        aspectRatio: f.width / Math.max(1, f.height),
      }));

      const res = await fetch("/api/paper-to-figure", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          paperTitle,
          paperText,
          figureRole: diagramRole,
          topology,
          paletteHexes: activeHexes,
          fontStyle,
          diagramLang,
          referenceSummary,
          designHint: designHint.trim() || undefined,
          refineInstruction: isRefine ? activeRefine : undefined,
          previousScene: isRefine ? displayPrep.scene : undefined,
          embeddedFigures,
          provider: vlmConfig.provider,
          baseUrl: vlmConfig.baseUrl,
          apiKey: vlmConfig.apiKey,
          model: vlmConfig.model,
        }),
      });
      const data = (await res.json()) as {
        scene?: ReconstructedScene;
        designRationaleZh?: string;
        layoutArchetype?: string;
        error?: string;
      };
      if (!res.ok || !data.scene) {
        throw new Error(data.error || `HTTP ${res.status}`);
      }

      setUploadedImageDataUrl(null);
      setHasCustomGenerated(true);
      setDesignRationale(data.designRationaleZh || "");
      setLayoutArchetype(data.layoutArchetype || "");
      if (isRefine) setRefineInput("");
      setBasePrep({
        scene: data.scene,
        canvasW: 1600,
        canvasH: 900,
        fullImageDataUrl: "",
        patchDataUrls: selectedEmbedded.map((f) => f.dataUrl),
        slideW: 13.333,
        slideH: 7.5,
      });
      setActivePresetId("original");
      setLiveFontOverride("keep");
      setCanvasViewMode("vector");
      notify(
        isRefine
          ? isEn
            ? "Figure refined!"
            : "已按指令完成构图精修！"
          : isEn
            ? "Generated organic editable figure!"
            : "已根据论文机制生成自由拓扑可编辑配图！"
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setGeneratingScene(false);
      setRefiningScene(false);
    }
  };

  const docExportTitle =
    studioMode === "reconstruct" ? uploadedTitle : paperTitle || "SciFig_Diagram";

  const handleExport = async (fmt: "visio" | "ppt" | "svg") => {
    if (exportingFmt) return;
    setExportingFmt(fmt);
    setErrorMsg(null);
    try {
      if (fmt === "visio") {
        const res = await exportStudioVisio(displayPrep, docExportTitle);
        if (res.visioSvg) {
          setVisioRenderedSvg(res.visioSvg);
        }
        const engine = res.skill === "Visiomaster" ? "Visiomaster" : "MS-VSDX";
        notify(
          isEn
            ? `${engine} exported ${res.fileName}`
            : `${engine} 已导出 ${res.fileName}`
        );
      } else if (fmt === "ppt") {
        const res = await exportStudioPptx(displayPrep, docExportTitle);
        const engine =
          res.skill === "scientific-illustrator"
            ? "Scientific Illustrator"
            : "PPTX";
        const passed = res.report?.passedDeterministicGate === true;
        notify(
          isEn
            ? `${engine} exported ${res.fileName}${passed ? " · Audit Passed" : ""}`
            : `${engine} 已导出 ${res.fileName}${passed ? " · 质检通过" : ""}`
        );
      } else {
        const svgOut =
          activePresetId === "original" && liveFontOverride === "keep" && visioRenderedSvg
            ? visioRenderedSvg
            : liveSvgString;
        const res = exportStudioSvg(svgOut, docExportTitle);
        notify(isEn ? `Saved ${res.fileName}` : `已导出 ${res.fileName}`);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setExportingFmt(null);
    }
  };

  const filteredPickerFigures = useMemo(() => {
    const pool =
      refFilterCat === "all"
        ? allFigures
        : allFigures.filter((f) => f.source_category === refFilterCat);
    return pool.slice(0, 36);
  }, [allFigures, refFilterCat]);

  return (
    <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-5 space-y-5">
      {/* 3D Sculptural Ceramic Studio Header */}
      <div className="relative overflow-hidden spatial-dark-stage rounded-3xl px-6 py-5 text-[#1f2530] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 animate-spatial-in">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 -bottom-6 h-20 bg-perspective-floor opacity-45"
        />

        <div className="relative space-y-0.5">
          <h1 className="text-xl sm:text-2xl font-extrabold tracking-tight text-[#1e2430]">
            {isEn ? "AI Figure Studio" : "AI 作图工坊"}
          </h1>
          <p className="text-xs text-slate-500">
            {isEn
              ? "1:1 editable Visio / PPT reconstruction & content-driven top-venue vector synthesis"
              : "1:1 可编辑 Visio / PPT 精准复刻 · 论文机制驱动的顶刊自由构图引擎"}
          </p>
        </div>

        <div className="relative flex flex-wrap items-center gap-2.5">
          <div className="inline-flex p-1 rounded-2xl bg-[#dfe4ec]/80 border border-white/85 shadow-[inset_0_2px_4px_rgba(15,23,42,0.08)]">
            <button
              type="button"
              onClick={() => setStudioMode("reconstruct")}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-bold transition-all ${
                studioMode === "reconstruct"
                  ? "spatial-pill-active"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <ImageIcon className="w-4 h-4 opacity-80" />
              <span>{isEn ? "1:1 Reconstruct" : "1:1 配图复刻"}</span>
            </button>
            <button
              type="button"
              onClick={() => setStudioMode("generate")}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-bold transition-all ${
                studioMode === "generate"
                  ? "spatial-pill-active"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Wand2 className="w-4 h-4 opacity-80" />
              <span>{isEn ? "Paper to Figure" : "论文智能生图"}</span>
            </button>
          </div>

          <button
            type="button"
            onClick={() => setShowApiConfig((v) => !v)}
            className={`inline-flex items-center gap-2 px-4 py-2.5 rounded-2xl text-sm font-semibold border transition-all ${
              showApiConfig
                ? "spatial-pill-active"
                : vlmConfig.apiKey.trim()
                  ? "bg-white/90 text-slate-700 border-slate-300/80 hover:bg-white shadow-xs"
                  : "spatial-pill-idle"
            }`}
          >
            <Settings2 className="w-4 h-4" />
            <span>
              {vlmConfig.apiKey.trim()
                ? isEn
                  ? "API Ready"
                  : "AI 已就绪"
                : isEn
                  ? "AI Key"
                  : "AI 配置"}
            </span>
          </button>
        </div>
      </div>

      {/* Collapsible API Configuration Drawer */}
      {showApiConfig && (
        <div className="spatial-glass-card rounded-2xl p-5 space-y-4 animate-spatial-in">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-bold text-slate-800">
              {isEn ? "Model API Settings" : "模型接口配置"}
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  updateConfig({
                    provider: "openai_compatible",
                    baseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1",
                    model: "qwen-vl-max-latest",
                  })
                }
                className="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-xs font-semibold text-slate-700"
              >
                Qwen-VL-Max (识图+生图)
              </button>
              <button
                type="button"
                onClick={() =>
                  updateConfig({
                    provider: "openai_compatible",
                    baseUrl: "https://api.openai.com/v1",
                    model: "gpt-4o",
                  })
                }
                className="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-xs font-semibold text-slate-700"
              >
                GPT-4o (识图+生图)
              </button>
              <button
                type="button"
                onClick={() =>
                  updateConfig({
                    provider: "gemini",
                    model: "gemini-2.5-flash",
                  })
                }
                className="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-xs font-semibold text-slate-700"
              >
                Gemini 2.5 (识图+生图)
              </button>
              <button
                type="button"
                onClick={() =>
                  updateConfig({
                    provider: "openai_compatible",
                    baseUrl: "https://api.deepseek.com/v1",
                    model: "deepseek-chat",
                  })
                }
                className="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-xs font-semibold text-slate-700"
              >
                DeepSeek-V3 (仅文本生图)
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {vlmConfig.provider === "openai_compatible" && (
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1.5">
                  Base URL
                </label>
                <input
                  type="text"
                  value={vlmConfig.baseUrl}
                  onChange={(e) => updateConfig({ baseUrl: e.target.value })}
                  placeholder="https://api.openai.com/v1"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 font-mono text-sm focus:outline-none focus:border-indigo-500"
                />
              </div>
            )}
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">
                Model
              </label>
              <input
                type="text"
                value={vlmConfig.model}
                onChange={(e) => updateConfig({ model: e.target.value })}
                placeholder="qwen-vl-max-latest"
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 font-mono text-sm focus:outline-none focus:border-indigo-500"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1.5">
                API Key
              </label>
              <input
                type="password"
                value={vlmConfig.apiKey}
                onChange={(e) => updateConfig({ apiKey: e.target.value })}
                placeholder="sk-..."
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 font-mono text-sm focus:outline-none focus:border-indigo-500"
              />
            </div>
          </div>
        </div>
      )}

      {/* Main Two-Column Studio */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* ==================== LEFT INPUT PANEL (5 cols) ==================== */}
        <div
          className="lg:col-span-5 spatial-glass-card rounded-3xl p-6 space-y-6 animate-spatial-in"
          style={{ animationDelay: "70ms" }}
        >
          {studioMode === "reconstruct" ? (
            <div className="space-y-5">
              <input
                ref={imgOrPdfInputRef}
                type="file"
                accept=".png,.jpg,.jpeg,.webp,.pdf,image/*,application/pdf"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleReconstructFileSelect(f);
                  e.target.value = "";
                }}
              />

              <div
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  const f = e.dataTransfer.files?.[0];
                  if (f) handleReconstructFileSelect(f);
                }}
                onClick={() => imgOrPdfInputRef.current?.click()}
                className="cursor-pointer rounded-2xl border-2 border-dashed border-slate-200 hover:border-indigo-500 bg-slate-50/70 hover:bg-indigo-50/30 py-10 px-6 text-center transition-all space-y-3"
              >
                <div className="w-12 h-12 rounded-2xl bg-indigo-100 text-indigo-600 mx-auto flex items-center justify-center">
                  {pdfParsing ? (
                    <Loader2 className="w-6 h-6 animate-spin" />
                  ) : (
                    <FileUp className="w-6 h-6" />
                  )}
                </div>
                <div className="text-base font-bold text-slate-800">
                  {pdfParsing
                    ? isEn
                      ? "Parsing PDF..."
                      : "正在解析 PDF 配图..."
                    : isEn
                      ? "Upload Figure or Paper PDF"
                      : "点击或拖拽上传配图 / 论文 PDF"}
                </div>
                <div className="text-sm text-slate-400">
                  {isEn
                    ? "PNG · JPG · PDF · Ctrl+V Paste"
                    : "支持 PNG · JPG · PDF · Ctrl+V 粘贴截图"}
                </div>
              </div>

              {pdfFigures.length > 0 && (
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-bold text-slate-800">
                      {isEn
                        ? `PDF Figures (${pdfFigures.length})`
                        : `检出配图（${pdfFigures.length}）`}
                    </span>
                    <button
                      type="button"
                      onClick={() => setStudioMode("generate")}
                      className="text-xs font-semibold text-indigo-600 hover:underline"
                    >
                      {isEn ? "Use PDF text to generate →" : "用该文生成新图 →"}
                    </button>
                  </div>
                  <div className="grid grid-cols-3 gap-2.5 max-h-56 overflow-y-auto">
                    {pdfFigures.map((fig) => {
                      const active = selectedPdfFigId === fig.id;
                      return (
                        <button
                          key={fig.id}
                          type="button"
                          onClick={() => {
                            setSelectedPdfFigId(fig.id);
                            loadTargetImageDataUrl(
                              fig.dataUrl,
                              `${paperTitle} - ${fig.label}`
                            );
                          }}
                          className={`rounded-xl border p-2 text-left transition-all ${
                            active
                              ? "border-indigo-600 ring-2 ring-indigo-500/20 bg-indigo-50/40"
                              : "border-slate-200 hover:border-slate-300 bg-white"
                          }`}
                        >
                          <div className="aspect-[16/10] bg-slate-50 rounded-lg overflow-hidden mb-1.5 flex items-center justify-center">
                            <img
                              src={fig.dataUrl}
                              alt={fig.label}
                              className="w-full h-full object-contain"
                            />
                          </div>
                          <div className="text-xs font-semibold text-slate-700 truncate">
                            {fig.label}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {uploadedImageDataUrl && (
                <div className="rounded-2xl border border-slate-200 bg-slate-50/60 p-3.5 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <input
                      type="text"
                      value={uploadedTitle}
                      onChange={(e) => setUploadedTitle(e.target.value)}
                      className="flex-1 text-sm font-semibold text-slate-800 bg-white px-3 py-1.5 rounded-xl border border-slate-200 focus:outline-none focus:border-indigo-500"
                    />
                    <button
                      type="button"
                      onClick={() => setUploadedImageDataUrl(null)}
                      className="p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-200/60"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>
                  <div className="max-h-44 rounded-xl bg-white border border-slate-200/70 p-2 flex items-center justify-center overflow-hidden">
                    <img
                      src={uploadedImageDataUrl}
                      alt={uploadedTitle}
                      className="max-h-40 object-contain"
                    />
                  </div>
                </div>
              )}

              {/* Dual Execution Mode Switcher */}
              <div className="space-y-2.5">
                <div className="grid grid-cols-2 gap-1.5 p-1 rounded-2xl bg-slate-100">
                  <button
                    type="button"
                    onClick={() => setSkillExecMode("streaming_api")}
                    className={`py-2 px-2.5 rounded-xl text-xs font-bold transition-all ${
                      skillExecMode === "streaming_api"
                        ? "bg-white text-indigo-700 shadow-sm"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {isEn ? "Streaming API + Self-Check" : "流式 API · 视觉自检"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setSkillExecMode("local_agent")}
                    className={`py-2 px-2.5 rounded-xl text-xs font-bold transition-all ${
                      skillExecMode === "local_agent"
                        ? "bg-white text-sky-700 shadow-sm"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {isEn ? "Local Skill Desktop Agent" : "本机 Skill · 控屏 Agent"}
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 px-1 text-xs font-medium text-slate-600">
                  <label className="inline-flex items-center gap-1.5 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={openDesktopWindow}
                      onChange={(e) => setOpenDesktopWindow(e.target.checked)}
                      className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                    />
                    <span>
                      {isEn
                        ? "Open live PPT / Visio window"
                        : "在电脑打开 PPT / Visio 实时显示"}
                    </span>
                  </label>
                  {skillExecMode === "streaming_api" && (
                    <label className="inline-flex items-center gap-1.5 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={enableVisualReview}
                        onChange={(e) => setEnableVisualReview(e.target.checked)}
                        className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                      />
                      <span>
                        {isEn ? "3-Round Pixel Fix" : "多轮标尺像素纠偏"}
                      </span>
                    </label>
                  )}
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <button
                    type="button"
                    onClick={() => handleRunReconstruct("visio")}
                    disabled={reconstructing || exportingFmt !== null}
                    className="h-12 px-3 rounded-2xl bg-[#1955A6] hover:bg-[#144487] text-white font-bold text-sm flex items-center justify-center gap-2 shadow-sm transition-all disabled:opacity-65"
                    title="Visiomaster Skill (.vsdx + SVG/PNG)"
                  >
                    {reconstructing && reconstructingTarget === "visio" ? (
                      <Loader2 className="w-4 h-4 animate-spin shrink-0" />
                    ) : (
                      <FileDown className="w-4 h-4 text-sky-200 shrink-0" />
                    )}
                    <span>
                      {reconstructing && reconstructingTarget === "visio"
                        ? reconstructStage === "skill"
                          ? isEn
                            ? "Visiomaster COM..."
                            : "Visiomaster 绘制中..."
                          : isEn
                            ? "Reconstructing..."
                            : "流式复刻中..."
                        : "Visio · Visiomaster"}
                    </span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handleRunReconstruct("ppt")}
                    disabled={reconstructing || exportingFmt !== null}
                    className="h-12 px-3 rounded-2xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-sm flex items-center justify-center gap-2 shadow-sm transition-all disabled:opacity-65"
                    title="Scientific Illustrator Skill (.pptx OOXML + COM)"
                  >
                    {reconstructing && reconstructingTarget === "ppt" ? (
                      <Loader2 className="w-4 h-4 animate-spin shrink-0" />
                    ) : (
                      <Sparkles className="w-4 h-4 text-amber-300 shrink-0" />
                    )}
                    <span>
                      {reconstructing && reconstructingTarget === "ppt"
                        ? reconstructStage === "skill"
                          ? isEn
                            ? "Sci-Illustrator..."
                            : "PPT 质检绘制中..."
                          : isEn
                            ? "Reconstructing..."
                            : "流式复刻中..."
                        : "PPT · Sci-Illustrator"}
                    </span>
                  </button>
                </div>

                {reconstructing && streamStageMsg ? (
                  <div className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-3.5 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-2 text-xs font-bold text-indigo-900 min-w-0">
                        <Loader2 className="w-3.5 h-3.5 animate-spin text-indigo-600 shrink-0" />
                        <span className="truncate">{streamStageMsg}</span>
                      </span>
                      <button
                        type="button"
                        onClick={handleCancelReconstruct}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white hover:bg-rose-50 text-rose-700 border border-rose-200 text-xs font-semibold shrink-0"
                      >
                        <X className="w-3 h-3" />
                        <span>{isEn ? "Stop" : "取消"}</span>
                      </button>
                    </div>
                    {streamLogs.length > 0 && (
                      <div className="max-h-24 overflow-y-auto rounded-xl bg-white/80 border border-indigo-100 px-2.5 py-2 space-y-1 text-xs text-slate-600 font-mono">
                        {streamLogs.slice(-6).map((ln, idx) => (
                          <div key={idx} className="truncate">
                            {ln}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => handleRunReconstruct("preview")}
                    disabled={reconstructing || exportingFmt !== null}
                    className="w-full h-10 rounded-xl bg-slate-100 hover:bg-slate-200/80 text-slate-700 font-semibold text-xs flex items-center justify-center gap-2 transition-all disabled:opacity-60"
                  >
                    {reconstructing && reconstructingTarget === "preview" ? (
                      <>
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        <span>{isEn ? "Parsing Vector Scene..." : "正在 1:1 矢量拆解..."}</span>
                      </>
                    ) : (
                      <>
                        <Columns2 className="w-3.5 h-3.5 text-slate-500" />
                        <span>
                          {isEn
                            ? "Vector Preview Only (Edit Palette First)"
                            : "仅矢量预览（先改配色，再导出）"}
                        </span>
                      </>
                    )}
                  </button>
                )}
              </div>
            </div>
          ) : (
            <div className="space-y-5">
              {/* 1. Clean 4-Segment Role Selector */}
              <div className="space-y-2">
                <label className="block text-sm font-bold text-slate-800">
                  {isEn ? "Figure Type" : "配图类型"}
                </label>
                <div className="grid grid-cols-4 gap-1.5 p-1 rounded-2xl bg-slate-100">
                  {(
                    [
                      { id: "motivation", zh: "动机图", en: "Motivation" },
                      { id: "flowchart", zh: "流程图", en: "Flowchart" },
                      { id: "architecture", zh: "模型图", en: "Model" },
                      { id: "results", zh: "结果图", en: "Results" },
                    ] as const
                  ).map((r) => {
                    const active = diagramRole === r.id;
                    return (
                      <button
                        key={r.id}
                        type="button"
                        onClick={() => handleSelectRole(r.id)}
                        className={`py-2.5 rounded-xl text-sm font-bold transition-all ${
                          active
                            ? "bg-white text-indigo-700 shadow-sm"
                            : "text-slate-600 hover:text-slate-900"
                        }`}
                      >
                        {isEn ? r.en : r.zh}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* 2. Minimalist Reference Style Selector */}
              {refFigure ? (
                <div className="flex items-center gap-3 rounded-2xl border border-indigo-200/90 bg-indigo-50/40 p-3">
                  <img
                    src={refFigure.thumb_url}
                    alt={refFigure.paper_title}
                    className="w-20 h-14 object-contain rounded-xl bg-white border border-slate-200/80 p-1 shrink-0"
                  />
                  <div className="min-w-0 flex-1 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-indigo-900 truncate">
                        {formatVenue(refFigure.venue, locale)} {refFigure.venue_year}
                      </span>
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => setShowRefPicker(true)}
                          className="text-xs font-semibold text-indigo-600 hover:underline"
                        >
                          {isEn ? "Change" : "更换"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setRefFigureId(null)}
                          className="text-slate-400 hover:text-slate-700"
                        >
                          <X className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                    <div className="flex h-2.5 rounded-full overflow-hidden">
                      {refFigure.color_palette.map((sw, idx) => (
                        <span
                          key={idx}
                          style={{ backgroundColor: sw.hex, flex: sw.ratio }}
                        />
                      ))}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="flex items-center justify-between px-4 py-3 rounded-2xl bg-slate-50 border border-slate-200/80">
                  <span className="text-sm font-semibold text-slate-700 flex items-center gap-2">
                    <Palette className="w-4 h-4 text-indigo-600" />
                    {isEn
                      ? "Reference Top-Venue Style & Palette"
                      : "参考画廊顶刊构图风格与配色"}
                  </span>
                  <button
                    type="button"
                    onClick={() => setShowRefPicker(true)}
                    className="px-3 py-1.5 rounded-xl bg-white hover:bg-indigo-50 text-indigo-700 border border-slate-200 text-xs font-bold transition-colors"
                  >
                    {isEn ? "Pick Reference" : "挑选母版"}
                  </button>
                </div>
              )}

              {/* 3. Paper Content */}
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <label className="text-sm font-bold text-slate-800">
                    {isEn ? "Paper Content" : "论文内容"}
                  </label>
                  <div className="flex items-center gap-2">
                    <input
                      ref={paperDocInputRef}
                      type="file"
                      accept=".pdf,.tex,.md,.txt,application/pdf,text/plain"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) handlePaperDocUpload(f);
                        e.target.value = "";
                      }}
                    />
                    <button
                      type="button"
                      onClick={() => paperDocInputRef.current?.click()}
                      disabled={pdfParsing}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold transition-colors"
                    >
                      {pdfParsing ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <FileText className="w-3.5 h-3.5" />
                      )}
                      <span>{isEn ? "Upload PDF / TeX" : "上传 PDF / LaTeX"}</span>
                    </button>
                    <input
                      ref={extraSubfigInputRef}
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (!f) return;
                        const reader = new FileReader();
                        reader.onload = () => {
                          if (typeof reader.result === "string") {
                            const img = new Image();
                            img.onload = () => {
                              const newId = `custom_${Date.now()}`;
                              const item: ExtractedPdfFigure = {
                                id: newId,
                                page: 1,
                                label: f.name.replace(/\.[^.]+$/, "").slice(0, 16),
                                caption: "Uploaded Result Plot",
                                kind: "result",
                                width: img.naturalWidth || 800,
                                height: img.naturalHeight || 500,
                                dataUrl: reader.result as string,
                              };
                              setPdfFigures((prev) => [item, ...prev]);
                              setEmbeddedFigIds((prev) => [newId, ...prev].slice(0, 2));
                              notify(isEn ? "Result plot attached" : "已添加实验结果子图");
                            };
                            img.src = reader.result;
                          }
                        };
                        reader.readAsDataURL(f);
                        e.target.value = "";
                      }}
                    />
                    <button
                      type="button"
                      onClick={() => extraSubfigInputRef.current?.click()}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-xs font-semibold transition-colors"
                      title={isEn ? "Attach result plot image" : "上传论文实验结果子图嵌入画布"}
                    >
                      <ImageIcon className="w-3.5 h-3.5" />
                      <span>{isEn ? "+ Subfigure" : "+ 结果子图"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        const s = SAMPLE_PAPER_INPUTS[diagramRole];
                        setPaperTitle(s.title);
                        setPaperText(s.abstractAndMethod);
                        setHasCustomGenerated(false);
                        setBasePrep({
                          scene: DEMO_STUDIO_SCENES[diagramRole].scene,
                          canvasW: 1600,
                          canvasH: 900,
                          fullImageDataUrl: "",
                          patchDataUrls: [],
                          slideW: 13.333,
                          slideH: 7.5,
                        });
                        notify(isEn ? "Sample loaded" : "已载入示例");
                      }}
                      className="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold transition-colors"
                    >
                      {isEn ? "Sample" : "示例"}
                    </button>
                  </div>
                </div>

                {/* Selectable PDF Result Subfigures Strip (auto-shown when PDF has figures or user attached a plot) */}
                {pdfFigures.length > 0 && (
                  <div className="rounded-2xl border border-indigo-100 bg-indigo-50/35 p-3 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-slate-700">
                        {isEn
                          ? `Embed Paper Figures (${embeddedFigIds.length}/2)`
                          : `嵌入论文真实配图（已选 ${embeddedFigIds.length}/2）`}
                      </span>
                      {embeddedFigIds.length > 0 && (
                        <button
                          type="button"
                          onClick={() => setEmbeddedFigIds([])}
                          className="text-xs text-slate-500 hover:text-slate-800"
                        >
                          {isEn ? "None" : "不嵌入"}
                        </button>
                      )}
                    </div>
                    <div className="flex gap-2 overflow-x-auto pb-1">
                      {pdfFigures.map((fig) => {
                        const checked = embeddedFigIds.includes(fig.id);
                        return (
                          <button
                            key={fig.id}
                            type="button"
                            onClick={() => {
                              setEmbeddedFigIds((prev) =>
                                prev.includes(fig.id)
                                  ? prev.filter((x) => x !== fig.id)
                                  : [...prev, fig.id].slice(-2)
                              );
                            }}
                            className={`relative shrink-0 w-24 rounded-xl border p-1.5 bg-white transition-all ${
                              checked
                                ? "border-indigo-600 ring-2 ring-indigo-500/20"
                                : "border-slate-200 opacity-75 hover:opacity-100"
                            }`}
                            title={fig.caption}
                          >
                            <div className="aspect-[16/10] bg-slate-50 rounded-lg overflow-hidden flex items-center justify-center">
                              <img
                                src={fig.dataUrl}
                                alt={fig.label}
                                className="w-full h-full object-contain"
                              />
                            </div>
                            <div className="text-xs font-semibold text-slate-700 truncate mt-1">
                              {fig.label}
                            </div>
                            {checked && (
                              <span className="absolute top-1.5 right-1.5 w-4 h-4 rounded-full bg-indigo-600 text-white flex items-center justify-center">
                                <Check className="w-2.5 h-2.5" />
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}

                <input
                  type="text"
                  value={paperTitle}
                  onChange={(e) => setPaperTitle(e.target.value)}
                  placeholder={isEn ? "Paper Title..." : "论文标题..."}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-800 focus:outline-none focus:border-indigo-500"
                />

                <textarea
                  rows={5}
                  value={paperText}
                  onChange={(e) => setPaperText(e.target.value)}
                  placeholder={
                    isEn
                      ? "Paste abstract, method equations, module names, and key metrics..."
                      : "粘贴论文摘要、核心模块、公式与实验指标（上传 PDF 将自动填入）..."
                  }
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm text-slate-700 leading-relaxed focus:outline-none focus:border-indigo-500"
                />

                <input
                  type="text"
                  value={designHint}
                  onChange={(e) => setDesignHint(e.target.value)}
                  placeholder={
                    isEn
                      ? "Optional visual emphasis (e.g. zoom-in core attention block on right, add 3D tensors & skip arcs)"
                      : "可选 · 补充构图重点（如：左侧主干 + 右侧放大核心模块，或双流交叉融合 + 残差跳连）"
                  }
                  className="w-full px-3.5 py-2 rounded-xl border border-slate-200/90 bg-slate-50/70 focus:bg-white text-xs text-slate-700 focus:outline-none focus:border-indigo-500 transition-colors"
                />
              </div>

              {/* 4. Clean 3-Select Row (Organic Top-Venue Topologies) */}
              <div className="grid grid-cols-3 gap-2.5">
                <div>
                  <label className="block text-xs font-semibold text-slate-500 mb-1.5">
                    {isEn ? "Composition" : "构图范式"}
                  </label>
                  <select
                    value={topology}
                    onChange={(e) => setTopology(e.target.value)}
                    className="w-full px-2.5 py-2.5 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-800 focus:outline-none focus:border-indigo-500"
                  >
                    <option value="auto-adaptive">
                      {isEn ? "AI Adaptive (Free)" : "AI 依文自由构图"}
                    </option>
                    <option value="backbone-zoom">
                      {isEn ? "Backbone + Zoom-in" : "主干 + 局部放大"}
                    </option>
                    <option value="dual-branch-cross">
                      {isEn ? "Multi-Branch Fusion" : "双流交叉融合"}
                    </option>
                    <option value="encoder-decoder-skip">
                      {isEn ? "Pyramid + Skip Arcs" : "编解码金字塔"}
                    </option>
                    <option value="asymmetric-teaser">
                      {isEn ? "Asymmetric Teaser" : "非对称痛点实证"}
                    </option>
                    <option value="iterative-loop">
                      {isEn ? "Iterative Loop" : "闭环反馈优化"}
                    </option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-500 mb-1.5">
                    {isEn ? "Font" : "字体"}
                  </label>
                  <select
                    value={fontStyle}
                    onChange={(e) =>
                      setFontStyle(e.target.value === "sans" ? "sans" : "serif")
                    }
                    className="w-full px-2.5 py-2.5 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-800 focus:outline-none focus:border-indigo-500"
                  >
                    <option value="serif">Times 衬线</option>
                    <option value="sans">Arial 无衬线</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-500 mb-1.5">
                    {isEn ? "Language" : "语言"}
                  </label>
                  <select
                    value={diagramLang}
                    onChange={(e) =>
                      setDiagramLang(e.target.value === "zh" ? "zh" : "en")
                    }
                    className="w-full px-2.5 py-2.5 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-800 focus:outline-none focus:border-indigo-500"
                  >
                    <option value="en">English</option>
                    <option value="zh">中文</option>
                  </select>
                </div>
              </div>

              {/* 5. Single Primary CTA */}
              <button
                type="button"
                onClick={() => void handleRunPaperToFigure()}
                disabled={generatingScene || refiningScene}
                className="w-full h-12 rounded-2xl bg-gradient-to-b from-[#3b4454] to-[#262d38] hover:from-[#444e60] hover:to-[#2e3643] text-white font-bold text-sm flex items-center justify-center gap-2 shadow-[0_12px_26px_-10px_rgba(15,23,42,0.45),inset_0_1px_0_rgba(255,255,255,0.22)] transition-all disabled:opacity-65"
              >
                {generatingScene ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>
                      {isEn
                        ? "Designing Top-Venue Composition..."
                        : "正在依论文机制自由构图..."}
                    </span>
                  </>
                ) : (
                  <>
                    <Wand2 className="w-4 h-4 text-amber-300" />
                    <span>
                      {isEn
                        ? "Generate Top-Venue Editable Figure"
                        : "生成顶刊风格可编辑配图"}
                    </span>
                  </>
                )}
              </button>
            </div>
          )}

          {errorMsg && (
            <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-sm text-rose-700 leading-relaxed space-y-2">
              <div>{errorMsg}</div>
              {errorCode === "CLAUDE_NOT_LOGGED_IN" && (
                <button
                  type="button"
                  onClick={() => {
                    setSkillExecMode("streaming_api");
                    setErrorMsg(null);
                    setErrorCode(null);
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold transition-colors"
                >
                  {isEn
                    ? "Switch to Streaming API + Desktop Mode"
                    : "一键切换为「流式 API · 视觉自检」控屏模式"}
                </button>
              )}
            </div>
          )}
        </div>

        {/* ==================== RIGHT LIVE VECTOR WORKBENCH (7 cols) ==================== */}
        <div
          className="lg:col-span-7 spatial-glass-card rounded-3xl overflow-hidden flex flex-col animate-spatial-in"
          style={{ animationDelay: "130ms" }}
        >
          {/* Minimalist Canvas Header */}
          <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              {uploadedImageDataUrl ? (
                <>
                <div className="inline-flex p-1 rounded-xl bg-slate-100">
                  <button
                    type="button"
                    onClick={() => setCanvasViewMode("vector")}
                    className={`px-3 py-1 rounded-lg text-xs font-bold transition-all ${
                      canvasViewMode === "vector"
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-600"
                    }`}
                  >
                    {isEn ? "Vector" : "矢量图"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setCanvasViewMode("split")}
                    className={`inline-flex items-center gap-1 px-3 py-1 rounded-lg text-xs font-bold transition-all ${
                      canvasViewMode === "split"
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-600"
                    }`}
                  >
                    <Columns2 className="w-3.5 h-3.5" />
                    {isEn ? "Compare" : "对比"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setCanvasViewMode("original")}
                    className={`px-3 py-1 rounded-lg text-xs font-bold transition-all ${
                      canvasViewMode === "original"
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-600"
                    }`}
                  >
                    {isEn ? "Original" : "原图"}
                  </button>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setCropPatchMode((v) => {
                      const next = !v;
                      if (next) setCanvasViewMode("original");
                      return next;
                    });
                  }}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold border transition-all whitespace-nowrap ${
                    cropPatchMode
                      ? "bg-sky-600 text-white border-sky-600 shadow-sm"
                      : manualPatches.length > 0
                        ? "bg-sky-50 text-sky-800 border-sky-300 hover:bg-sky-100"
                        : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                  }`}
                  title={
                    isEn
                      ? "Drag on Original view to lock result plots as crisp screenshots"
                      : "在原图上拖拽框选结果图/热力图，复刻时高清截图直插"
                  }
                >
                  <Crop className="w-3.5 h-3.5 shrink-0" />
                  <span>
                    {isEn ? "Crop Result Plot" : "框选结果图"}
                    {manualPatches.length > 0 ? ` (${manualPatches.length})` : ""}
                  </span>
                </button>
                {manualPatches.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setManualPatches([])}
                    className="px-2 py-1 rounded-lg text-xs font-semibold text-slate-500 hover:text-rose-600 hover:bg-rose-50 whitespace-nowrap shrink-0"
                  >
                    {isEn ? "Clear" : "清空"}
                  </button>
                )}
                </>
              ) : (
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-sm font-bold text-slate-800">
                    {isEn ? "Live Vector Preview" : "实时矢量预览"}
                  </span>
                  {layoutArchetype && (
                    <span className="px-2 py-0.5 rounded-lg bg-indigo-50 text-indigo-700 border border-indigo-200/70 text-[11px] font-bold">
                      {layoutArchetype}
                    </span>
                  )}
                  <span className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-slate-100 text-slate-500 text-[11px] font-mono">
                    {displayPrep.scene.containers.length} {isEn ? "shapes" : "模块"} ·{" "}
                    {displayPrep.scene.connectors.length} {isEn ? "links" : "连线"} ·{" "}
                    {displayPrep.scene.texts.length} {isEn ? "labels" : "标注"}
                  </span>
                </div>
              )}
            </div>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => setDotGrid((d) => !d)}
                className={`p-2 rounded-xl border transition-colors ${
                  dotGrid
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-white text-slate-600 border-slate-200"
                }`}
                title={isEn ? "Toggle Grid" : "切换网格"}
              >
                <Grid className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.max(60, z - 20))}
                className="p-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700"
              >
                <ZoomOut className="w-4 h-4" />
              </button>
              <span className="text-xs font-mono font-semibold w-12 text-center text-slate-700">
                {zoom}%
              </span>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.min(200, z + 20))}
                className="p-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700"
              >
                <ZoomIn className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={() => setZoom(100)}
                className="p-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700"
              >
                <RotateCcw className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* AI Design Rationale Banner (shown when generated/refined) */}
          {designRationale && studioMode === "generate" && (
            <div className="px-5 py-2.5 bg-indigo-50/55 border-b border-indigo-100/80 flex items-center gap-2 text-xs text-indigo-950">
              <Sparkles className="w-3.5 h-3.5 text-indigo-600 shrink-0" />
              <span className="font-medium leading-relaxed">{designRationale}</span>
            </div>
          )}

          {/* Spacious Dot-Grid Vector Viewport */}
          <div
            className={`min-h-[440px] max-h-[600px] overflow-auto p-6 flex items-center justify-center ${
              dotGrid ? "bg-canvas-dots" : "bg-slate-50/60"
            }`}
          >
            {canvasViewMode === "original" && uploadedImageDataUrl ? (
              <PatchRegionSelector
                src={uploadedImageDataUrl}
                alt={uploadedTitle}
                enabled={cropPatchMode}
                patches={manualPatches}
                onChange={setManualPatches}
                zoomPct={zoom}
                isEn={isEn}
                imgClassName="rounded-2xl shadow-md border border-slate-200/80 bg-white"
              />
            ) : canvasViewMode === "split" && uploadedImageDataUrl ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-5 w-full items-center">
                <div className="rounded-2xl bg-white p-3 shadow-sm border border-slate-200">
                  <img
                    src={uploadedImageDataUrl}
                    alt="Original"
                    className="w-full h-auto object-contain rounded-lg"
                  />
                </div>
                {desktopRenderedPng &&
                activePresetId === "original" &&
                liveFontOverride === "keep" ? (
                  <div className="rounded-2xl bg-white p-3 shadow-sm border border-indigo-200">
                    <img
                      src={desktopRenderedPng}
                      alt="Rendered 1:1 Output"
                      className="w-full h-auto object-contain rounded-lg"
                    />
                  </div>
                ) : (
                  <div
                    className="rounded-2xl bg-white p-3 shadow-sm border border-indigo-200"
                    dangerouslySetInnerHTML={{ __html: liveSvgString }}
                  />
                )}
              </div>
            ) : (
              <div
                style={{
                  width: `${zoom}%`,
                  maxWidth: zoom === 100 ? "100%" : "none",
                }}
                className="rounded-2xl shadow-[0_26px_60px_-20px_rgba(15,23,42,0.22),0_0_0_1px_rgba(148,163,184,0.26)] bg-white overflow-hidden transition-all duration-300 hover:-translate-y-0.5"
                dangerouslySetInnerHTML={{ __html: liveSvgString }}
              />
            )}
          </div>

          {/* Iterative One-Line AI Refinement Bar (Paper-to-Figure mode) */}
          {studioMode === "generate" && (
            <div className="px-6 py-4 border-t border-slate-100 bg-slate-50/60 space-y-2.5">
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={refineInput}
                  onChange={(e) => setRefineInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && refineInput.trim() && !refiningScene && !generatingScene) {
                      void handleRunPaperToFigure(refineInput);
                    }
                  }}
                  placeholder={
                    isEn
                      ? "Refine layout with one sentence (e.g. pull out a magnified block panel on the right, add skip arcs)..."
                      : "一句话 AI 精修当前构图（如：把核心模块拉到右侧放大细节、改双分支交叉融合、增加残差跳连弧线）..."
                  }
                  className="flex-1 px-3.5 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 focus:outline-none focus:border-indigo-500"
                />
                <button
                  type="button"
                  disabled={!refineInput.trim() || refiningScene || generatingScene}
                  onClick={() => void handleRunPaperToFigure(refineInput)}
                  className="px-4 py-2 rounded-xl bg-slate-900 hover:bg-indigo-700 text-white text-xs font-bold inline-flex items-center gap-1.5 transition-colors disabled:opacity-50 shrink-0"
                >
                  {refiningScene ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="w-3.5 h-3.5 text-amber-300" />
                  )}
                  <span>{isEn ? "Refine" : "精修"}</span>
                </button>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-semibold text-slate-400 mr-1">
                  {isEn ? "Quick Tweaks:" : "快捷精修："}
                </span>
                {(
                  [
                    {
                      zh: "+ 右侧核心模块放大块",
                      en: "+ Right Zoom-in Block",
                      prompt:
                        "保持左侧为精简主架构，把论文最核心的创新模块单独拉到右侧 32% 区域做虚线放大细节块（含算子圆圈与内部残差连接），不要三等分。",
                    },
                    {
                      zh: "改双分支交叉融合",
                      en: "Dual-Branch Cross Fusion",
                      prompt:
                        "打破三列布局，改为上下非对称双分支输入编码 -> 中央圆形 ⊕/⊗ 交叉融合中心 -> 右侧多目标输出与实证图表。",
                    },
                    {
                      zh: "+ 3D特征块与跳跃弧线",
                      en: "+ 3D Tensors & Skip Arcs",
                      prompt:
                        "用 3D cuboid 特征块与梯形编码器替代平铺矩形，并增加顶部平滑 curve 残差跳跃连接弧线。",
                    },
                    {
                      zh: "精简文字增留白",
                      en: "Less Text, More Whitespace",
                      prompt:
                        "精简每个框内文字为 2–4 个关键词与紧凑上下标公式，扩大模块间距与画布留白，达到 Nature / NeurIPS 极简出版感。",
                    },
                  ] as const
                ).map((chip) => (
                  <button
                    key={chip.zh}
                    type="button"
                    disabled={refiningScene || generatingScene}
                    onClick={() => void handleRunPaperToFigure(chip.prompt)}
                    className="px-2.5 py-1 rounded-lg bg-white hover:bg-indigo-50 text-slate-600 hover:text-indigo-700 border border-slate-200/80 text-[11px] font-semibold transition-colors disabled:opacity-50"
                  >
                    {isEn ? chip.en : chip.zh}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Clean Streamlined Palette, Font & Export Bar */}
          <div className="p-6 border-t border-slate-100 bg-white space-y-5">
            {/* Palette Header + Font Switch */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="text-sm font-bold text-slate-800">
                {isEn ? "Palette & Font" : "配色与字体"}
              </span>

              <div className="inline-flex p-1 rounded-xl bg-slate-100 text-xs font-bold">
                {(
                  [
                    { id: "keep", label: isEn ? "Default" : "默认" },
                    { id: "serif", label: "Times 衬线" },
                    { id: "sans", label: "Arial 无衬线" },
                  ] as const
                ).map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setLiveFontOverride(f.id)}
                    className={`px-3 py-1.5 rounded-lg transition-all ${
                      liveFontOverride === f.id
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Sleek Continuous 5-Color Interactive Ribbon */}
            <div
              className="h-8 rounded-2xl overflow-hidden flex border border-slate-200/80 shadow-inner"
              title={isEn ? "Click any color to customize" : "点击任意色块可自由调色"}
            >
              {activeHexes.slice(0, 5).map((hex, idx) => (
                <label
                  key={idx}
                  style={{ backgroundColor: hex }}
                  className="flex-1 h-full cursor-pointer hover:brightness-105 transition-all relative"
                  title={hex}
                >
                  <input
                    type="color"
                    value={hex.startsWith("#") && hex.length === 7 ? hex : "#3B6FB6"}
                    onChange={(e) => {
                      const next = [...activeHexes];
                      next[idx] = e.target.value.toUpperCase();
                      setActiveHexes(next);
                      setActivePresetId("custom");
                    }}
                    className="sr-only"
                  />
                </label>
              ))}
            </div>

            {/* Clean Spacious Preset Chips */}
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setActivePresetId("original")}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-bold border transition-all ${
                  activePresetId === "original"
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-white text-slate-600 border-slate-200 hover:border-slate-300"
                }`}
              >
                {isEn ? "Original" : "原版"}
              </button>

              {refFigure && (
                <button
                  type="button"
                  onClick={() => {
                    setActiveHexes(refFigure.color_palette.map((c) => c.hex));
                    setActivePresetId(`ref:${refFigure.id}`);
                  }}
                  className={`px-3.5 py-1.5 rounded-xl text-xs font-bold border transition-all ${
                    activePresetId === `ref:${refFigure.id}`
                      ? "bg-indigo-600 text-white border-indigo-600"
                      : "bg-indigo-50 text-indigo-700 border-indigo-200 hover:bg-indigo-100"
                  }`}
                >
                  {isEn ? "Master Style" : "母版色卡"}
                </button>
              )}

              {ACADEMIC_PALETTE_PRESETS.map((preset) => {
                const active = activePresetId === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => {
                      setActiveHexes(preset.hexes);
                      setActivePresetId(preset.id);
                    }}
                    className={`inline-flex items-center gap-2 px-3.5 py-1.5 rounded-xl text-xs font-semibold border transition-all ${
                      active
                        ? "border-indigo-600 bg-indigo-50 text-indigo-900 ring-1 ring-indigo-500/20"
                        : "border-slate-200 bg-white text-slate-700 hover:border-slate-300"
                    }`}
                  >
                    <span className="inline-flex -space-x-1">
                      {preset.hexes.slice(0, 3).map((h, i) => (
                        <span
                          key={i}
                          style={{ backgroundColor: h }}
                          className="w-3 h-3 rounded-full border border-white"
                        />
                      ))}
                    </span>
                    <span>{isEn ? preset.nameEn : preset.nameZh}</span>
                  </button>
                );
              })}
            </div>

            {/* 3 Bold Vector Export Buttons */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
              <button
                type="button"
                onClick={() => handleExport("visio")}
                disabled={exportingFmt !== null || reconstructing}
                className="h-11 px-4 rounded-2xl bg-[#1955A6] hover:bg-[#144487] text-white font-bold text-sm flex items-center justify-center gap-2 shadow-sm transition-all disabled:opacity-60"
                title="Visiomaster Skill (.vsdx)"
              >
                {exportingFmt === "visio" ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <FileDown className="w-4 h-4 text-sky-200" />
                )}
                <span>
                  {exportingFmt === "visio"
                    ? isEn
                      ? "Visiomaster COM..."
                      : "Visiomaster 生成中..."
                    : "Visio · Visiomaster"}
                </span>
              </button>

              <button
                type="button"
                onClick={() => handleExport("ppt")}
                disabled={exportingFmt !== null || reconstructing}
                className="h-11 px-4 rounded-2xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-sm flex items-center justify-center gap-2 shadow-sm transition-all disabled:opacity-60"
                title="Scientific Illustrator Skill (.pptx)"
              >
                {exportingFmt === "ppt" ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <Sparkles className="w-4 h-4 text-amber-300" />
                )}
                <span>
                  {exportingFmt === "ppt"
                    ? isEn
                      ? "Sci-Illustrator..."
                      : "Sci-Illustrator 质检中..."
                    : "PPT · Sci-Illustrator"}
                </span>
              </button>

              <button
                type="button"
                onClick={() => handleExport("svg")}
                disabled={exportingFmt !== null || reconstructing}
                className="h-11 px-4 rounded-2xl bg-slate-900 hover:bg-slate-800 text-white font-bold text-sm flex items-center justify-center gap-2 shadow-sm transition-all disabled:opacity-60"
              >
                <FileCode2 className="w-4 h-4 text-emerald-300" />
                <span>{isEn ? "Export SVG (.svg)" : "导出 SVG (.svg)"}</span>
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Gallery Style Reference Picker Modal */}
      {showRefPicker && (
        <div
          onClick={() => setShowRefPicker(false)}
          className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-white rounded-3xl border border-slate-200 shadow-2xl w-full max-w-4xl max-h-[82vh] flex flex-col overflow-hidden"
          >
            <div className="p-5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Layers className="w-5 h-5 text-indigo-600" />
                <h3 className="text-base font-extrabold text-slate-900">
                  {isEn ? "Select Reference Figure" : "选择参考配色母版"}
                </h3>
              </div>

              <div className="flex items-center gap-2">
                {(
                  [
                    { id: "all", zh: "精选", en: "Featured" },
                    { id: "math_modeling", zh: "美赛 O 奖", en: "MCM O-Prize" },
                    { id: "journal", zh: "顶刊", en: "Journals" },
                    { id: "conference", zh: "顶会", en: "Conferences" },
                  ] as const
                ).map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setRefFilterCat(tab.id)}
                    className={`px-3 py-1.5 rounded-xl text-xs font-bold ${
                      refFilterCat === tab.id
                        ? "bg-slate-900 text-white"
                        : "bg-slate-100 text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {isEn ? tab.en : tab.zh}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => setShowRefPicker(false)}
                  className="p-2 rounded-xl text-slate-400 hover:text-slate-800"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            <div className="p-5 overflow-y-auto grid grid-cols-2 sm:grid-cols-3 gap-4">
              {filteredPickerFigures.map((fig) => {
                const selected = refFigureId === fig.id;
                return (
                  <button
                    key={fig.id}
                    type="button"
                    onClick={() => {
                      setRefFigureId(fig.id);
                      setShowRefPicker(false);
                      notify(
                        isEn
                          ? `Applied ${fig.venue} ${fig.venue_year}`
                          : `已应用 ${fig.venue} ${fig.venue_year} 色卡`
                      );
                    }}
                    className={`rounded-2xl border p-3 text-left transition-all flex flex-col gap-2.5 ${
                      selected
                        ? "border-indigo-600 ring-2 ring-indigo-500/20 bg-indigo-50/30"
                        : "border-slate-200 hover:border-indigo-400 bg-white"
                    }`}
                  >
                    <div className="aspect-[16/10] rounded-xl bg-slate-50 p-2 flex items-center justify-center overflow-hidden">
                      <img
                        src={fig.thumb_url}
                        alt={fig.paper_title}
                        loading="lazy"
                        className="w-full h-full object-contain"
                      />
                    </div>
                    <div className="flex h-2.5 rounded-full overflow-hidden">
                      {fig.color_palette.map((sw, idx) => (
                        <span
                          key={idx}
                          style={{ backgroundColor: sw.hex, flex: sw.ratio }}
                        />
                      ))}
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-800 truncate">
                        {formatVenue(fig.venue, locale)} {fig.venue_year}
                      </span>
                      {selected && (
                        <Check className="w-4 h-4 text-indigo-600 shrink-0" />
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Toast */}
      {toast && (
        <div className="fixed bottom-6 right-6 z-50 px-4 py-3 rounded-2xl bg-slate-900 text-white text-sm font-semibold shadow-xl flex items-center gap-2">
          <Check className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>{toast}</span>
        </div>
      )}
    </div>
  );
}
