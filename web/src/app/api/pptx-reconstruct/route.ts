import { NextResponse } from "next/server";
import { parseAndRepairJsonObject } from "@/lib/json-repair";
import { streamVlmText } from "@/lib/vlm-stream";
import {
  RECONSTRUCT_SYSTEM_PROMPT,
  sanitizeReconstructedScene,
} from "@/lib/reconstruct-core";

export type {
  ArrowKind,
  DashKind,
  FontFamilyKind,
  ReconstructedConnector,
  ReconstructedContainer,
  ReconstructedPatch,
  ReconstructedScene,
  ReconstructedText,
} from "@/lib/reconstruct-core";

export async function GET() {
  const hasOpenAi = Boolean(process.env.VLM_API_KEY || process.env.OPENAI_API_KEY);
  const hasGemini = Boolean(process.env.GEMINI_API_KEY);
  return NextResponse.json({
    serverConfigured: hasOpenAi || hasGemini,
    defaultProvider: hasGemini && !hasOpenAi ? "gemini" : "openai_compatible",
    defaultModel:
      process.env.VLM_MODEL ||
      (hasGemini && !hasOpenAi ? "gemini-2.5-flash" : "qwen-vl-max-latest"),
  });
}

export async function POST(req: Request) {
  try {
    const body = (await req.json()) as {
      imageBase64?: string;
      mimeType?: string;
      paperTitle?: string;
      provider?: "openai_compatible" | "gemini";
      apiKey?: string;
      baseUrl?: string;
      model?: string;
    };

    const imageBase64 = (body.imageBase64 || "").replace(/^data:[^;]+;base64,/, "").trim();
    if (!imageBase64) {
      return NextResponse.json({ error: "Missing figure image data." }, { status: 400 });
    }
    const mimeType = body.mimeType || "image/png";

    const provider =
      body.provider ||
      (process.env.GEMINI_API_KEY && !process.env.VLM_API_KEY ? "gemini" : "openai_compatible");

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
      return NextResponse.json(
        {
          error:
            provider === "gemini"
              ? "未检测到 Gemini API Key，请在右上角「AI 配置」填入密钥。"
              : "请先点击右上角「AI 配置」填入多模态视觉模型 API Key（如 Qwen-VL-Max / GPT-4o / Gemini 2.5）。",
        },
        { status: 400 }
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
      return NextResponse.json(
        {
          error: `当前模型「${model}」仅支持纯文本，无法识图拆解！请点右上角「AI 配置」一键切换为支持视觉的 Qwen-VL-Max、GPT-4o 或 Gemini 2.5。`,
        },
        { status: 400 }
      );
    }

    const userPrompt = `Reverse-engineer this scientific paper figure ("${body.paperTitle || "Academic Figure"}") into an exact 1:1 scene graph JSON. Pay meticulous attention to: (1) serif vs sans-serif font family, bold, and italic styling on every label, (2) borderless inner cards vs heavy dashed outer frames, and (3) orthogonal 90-degree elbow connectors, block arrows, and curly/square brackets.`;

    const rawText = await streamVlmText({
      provider,
      apiKey,
      baseUrl: body.baseUrl || process.env.VLM_BASE_URL,
      model,
      systemPrompt: RECONSTRUCT_SYSTEM_PROMPT,
      userPrompt,
      images: [{ base64: imageBase64, mimeType }],
      maxTokens: 8192,
      temperature: 0.05,
      idleTimeoutMs: 120_000,
      totalTimeoutMs: 360_000,
      signal: req.signal,
    });

    if (!rawText.trim()) {
      return NextResponse.json(
        {
          error: `模型「${model}」返回了空内容，可能不支持图片输入；请在「AI 配置」切换为支持视觉的 Qwen-VL-Max / GPT-4o / Gemini 2.5。`,
        },
        { status: 422 }
      );
    }

    let parsed: Record<string, unknown>;
    try {
      parsed = parseAndRepairJsonObject(rawText);
    } catch (parseErr) {
      const snippet = rawText.replace(/\s+/g, " ").trim().slice(0, 140);
      return NextResponse.json(
        {
          error: `模型「${model}」未返回可解析的矢量 JSON（${
            parseErr instanceof Error ? parseErr.message : "格式异常"
          }）。请确认模型支持多模态识图。返回片段: ${snippet}`,
        },
        { status: 422 }
      );
    }

    const scene = sanitizeReconstructedScene(parsed);
    return NextResponse.json({ scene });
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    if (msg.startsWith("UPSTREAM_TIMEOUT:")) {
      return NextResponse.json(
        { error: msg.replace("UPSTREAM_TIMEOUT:", "").trim() },
        { status: 504 }
      );
    }
    return NextResponse.json(
      { error: `视觉拆解请求失败: ${msg}` },
      { status: 502 }
    );
  }
}
