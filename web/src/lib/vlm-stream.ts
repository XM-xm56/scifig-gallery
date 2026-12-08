import { coerceMessageContentToString } from "./json-repair";

export interface StreamImageInput {
  base64: string;
  mimeType: string;
}

export interface StreamVlmOptions {
  provider: "openai_compatible" | "gemini";
  apiKey: string;
  baseUrl?: string;
  model: string;
  systemPrompt: string;
  userPrompt: string;
  images: StreamImageInput[];
  maxTokens?: number;
  temperature?: number;
  idleTimeoutMs?: number;
  totalTimeoutMs?: number;
  signal?: AbortSignal;
  onProgress?: (info: { chars: number; reasoningChars: number }) => void;
}

/**
 * Streaming VLM client for OpenAI-compatible gateways & Gemini.
 * Uses `stream: true` (SSE) with generous per-chunk idle timeout (120s) + total
 * timeout (360s) so slow reasoning/thinking models (e.g. gpt-6.2-sol, Gemini 2.5
 * Pro, Qwen-VL-Max) NEVER hit a 95s first-byte timeout. Automatically falls back
 * if an upstream gateway ignores `stream: true` and returns plain JSON.
 */
export async function streamVlmText(opts: StreamVlmOptions): Promise<string> {
  const {
    provider,
    apiKey,
    model,
    systemPrompt,
    userPrompt,
    images,
    maxTokens = 8192,
    temperature = 0.05,
    idleTimeoutMs = 120_000,
    totalTimeoutMs = 360_000,
    signal,
    onProgress,
  } = opts;

  const controller = new AbortController();
  const onParentAbort = () => controller.abort();
  signal?.addEventListener("abort", onParentAbort, { once: true });

  let totalTimer: ReturnType<typeof setTimeout> | null = null;
  let idleTimer: ReturnType<typeof setTimeout> | null = null;
  let timedOutReason: string | null = null;

  const resetIdle = () => {
    if (idleTimer) clearTimeout(idleTimer);
    idleTimer = setTimeout(() => {
      timedOutReason = `上游模型连续 ${Math.round(idleTimeoutMs / 1000)} 秒未输出新内容，连接已超时。`;
      controller.abort();
    }, idleTimeoutMs);
  };

  totalTimer = setTimeout(() => {
    timedOutReason = `视觉拆解总耗时超过 ${Math.round(totalTimeoutMs / 1000)} 秒，已自动中止。`;
    controller.abort();
  }, totalTimeoutMs);

  const cleanup = () => {
    if (totalTimer) clearTimeout(totalTimer);
    if (idleTimer) clearTimeout(idleTimer);
    signal?.removeEventListener("abort", onParentAbort);
  };

  try {
    resetIdle();

    if (provider === "gemini") {
      const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(
        model
      )}:streamGenerateContent?alt=sse&key=${encodeURIComponent(apiKey)}`;

      const parts: Array<Record<string, unknown>> = [
        ...images.map((img) => ({
          inlineData: { mimeType: img.mimeType, data: img.base64 },
        })),
        { text: userPrompt },
      ];

      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          systemInstruction: { parts: [{ text: systemPrompt }] },
          contents: [{ role: "user", parts }],
          generationConfig: {
            temperature,
            maxOutputTokens: Math.max(maxTokens, 16384),
            responseMimeType: "application/json",
          },
        }),
      });

      if (!resp.ok) {
        const errTxt = await resp.text();
        throw new Error(`Gemini 接口错误 (${resp.status}): ${errTxt.slice(0, 240)}`);
      }

      const ct = resp.headers.get("content-type") || "";
      if (!resp.body || !ct.includes("text/event-stream")) {
        const txt = await resp.text();
        const data = JSON.parse(txt);
        const arr = Array.isArray(data) ? data : [data];
        let out = "";
        for (const chunk of arr) {
          const cparts: Array<{ thought?: boolean; text?: string }> =
            chunk?.candidates?.[0]?.content?.parts || [];
          for (const p of cparts) {
            if (!p?.thought && typeof p?.text === "string") out += p.text;
          }
        }
        return out;
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let contentAcc = "";
      let thoughtAcc = "";
      let lastReport = 0;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        resetIdle();
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split(/\r?\n/);
        buffer = lines.pop() || "";
        for (const rawLine of lines) {
          const line = rawLine.trim();
          if (!line.startsWith("data:")) continue;
          const payloadStr = line.slice(5).trim();
          if (!payloadStr || payloadStr === "[DONE]") continue;
          try {
            const obj = JSON.parse(payloadStr);
            const cparts: Array<{ thought?: boolean; text?: string }> =
              obj?.candidates?.[0]?.content?.parts || [];
            for (const p of cparts) {
              if (typeof p?.text !== "string") continue;
              if (p.thought) thoughtAcc += p.text;
              else contentAcc += p.text;
            }
          } catch {
            // ignore partial SSE chunk
          }
        }
        const now = Date.now();
        if (onProgress && now - lastReport > 450) {
          lastReport = now;
          onProgress({ chars: contentAcc.length, reasoningChars: thoughtAcc.length });
        }
      }
      return contentAcc.trim() || thoughtAcc.trim();
    }

    // OpenAI-compatible gateway (supports stream: true SSE + automatic non-stream fallback)
    const baseUrl = (opts.baseUrl || "https://dashscope.aliyuncs.com/compatible-mode/v1")
      .trim()
      .replace(/\/+$/, "");

    const buildBody = (maxTok: number, useStream: boolean) =>
      JSON.stringify({
        model,
        temperature,
        max_tokens: maxTok,
        stream: useStream,
        messages: [
          { role: "system", content: systemPrompt },
          {
            role: "user",
            content: [
              ...images.map((img) => ({
                type: "image_url",
                image_url: {
                  url: `data:${img.mimeType};base64,${img.base64}`,
                },
              })),
              { type: "text", text: userPrompt },
            ],
          },
        ],
      });

    const callGateway = (maxTok: number, useStream: boolean) =>
      fetch(`${baseUrl}/chat/completions`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${apiKey}`,
        },
        signal: controller.signal,
        body: buildBody(maxTok, useStream),
      });

    let resp = await callGateway(maxTokens, true);
    if (resp.status === 400) {
      const firstErr = await resp.text();
      if (/max_tokens|token|range|8192|4096/i.test(firstErr)) {
        const fallbackTok = maxTokens > 8192 ? 8192 : 4096;
        resp = await callGateway(fallbackTok, true);
        if (resp.status === 400 && fallbackTok > 4096) {
          resp = await callGateway(4096, true);
        }
      } else if (/stream/i.test(firstErr)) {
        resp = await callGateway(maxTokens, false);
      } else {
        throw new Error(
          `视觉模型接口拒绝请求 (400) — 请确认模型「${model}」支持图片输入: ${firstErr.slice(0, 220)}`
        );
      }
    }

    if (!resp.ok) {
      const errTxt = await resp.text();
      throw new Error(`视觉模型接口错误 (${resp.status}): ${errTxt.slice(0, 240)}`);
    }

    const ct = (resp.headers.get("content-type") || "").toLowerCase();

    // Non-streaming JSON fallback (if gateway ignores stream: true)
    if (!resp.body || (ct.includes("application/json") && !ct.includes("event-stream"))) {
      const respText = await resp.text();
      let data: Record<string, unknown>;
      try {
        data = JSON.parse(respText) as Record<string, unknown>;
      } catch {
        throw new Error(`上游接口返回了非 JSON 响应: ${respText.slice(0, 180)}`);
      }
      if (data?.error) {
        const errObj = data.error as { message?: string } | string;
        const detail =
          typeof errObj === "string"
            ? errObj
            : errObj?.message || JSON.stringify(errObj);
        throw new Error(`上游视觉模型报错（${model}）: ${detail.slice(0, 240)}`);
      }
      const choices = data?.choices as Array<{ message?: Record<string, unknown> }> | undefined;
      const msg = choices?.[0]?.message;
      const main = coerceMessageContentToString(msg?.content);
      if (main.trim()) return main;
      const reasoning = coerceMessageContentToString(msg?.reasoning_content);
      if (reasoning.trim()) return reasoning;
      if (typeof data?.output_text === "string" && data.output_text.trim()) {
        return data.output_text;
      }
      return "";
    }

    // True SSE stream reader
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let contentAcc = "";
    let reasoningAcc = "";
    let rawFallback = "";
    let lastReport = 0;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      resetIdle();
      const chunkStr = decoder.decode(value, { stream: true });
      rawFallback += chunkStr;
      buffer += chunkStr;
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() || "";

      for (const rawLine of lines) {
        const line = rawLine.trim();
        if (!line.startsWith("data:")) continue;
        const payloadStr = line.slice(5).trim();
        if (!payloadStr || payloadStr === "[DONE]") continue;
        try {
          const obj = JSON.parse(payloadStr) as Record<string, unknown>;
          if (obj?.error) {
            const errObj = obj.error as { message?: string } | string;
            const detail =
              typeof errObj === "string"
                ? errObj
                : errObj?.message || JSON.stringify(errObj);
            throw new Error(`上游流式报错（${model}）: ${detail.slice(0, 240)}`);
          }
          const choices = obj?.choices as
            | Array<{
                delta?: Record<string, unknown>;
                message?: Record<string, unknown>;
              }>
            | undefined;
          const delta = choices?.[0]?.delta || choices?.[0]?.message;
          if (delta) {
            const c = coerceMessageContentToString(delta.content);
            if (c) contentAcc += c;
            const r = coerceMessageContentToString(delta.reasoning_content);
            if (r) reasoningAcc += r;
          }
        } catch (err) {
          if (err instanceof Error && err.message.startsWith("上游流式报错")) {
            throw err;
          }
          // ignore malformed partial SSE data line
        }
      }

      const now = Date.now();
      if (onProgress && now - lastReport > 450) {
        lastReport = now;
        onProgress({ chars: contentAcc.length, reasoningChars: reasoningAcc.length });
      }
    }

    // Some proxies send plain JSON with text/plain or text/event-stream header without `data:` prefix
    if (!contentAcc.trim() && !reasoningAcc.trim() && rawFallback.trim().startsWith("{")) {
      try {
        const data = JSON.parse(rawFallback.trim()) as Record<string, unknown>;
        if (data?.error) {
          const errObj = data.error as { message?: string } | string;
          const detail =
            typeof errObj === "string"
              ? errObj
              : errObj?.message || JSON.stringify(errObj);
          throw new Error(`上游视觉模型报错（${model}）: ${detail.slice(0, 240)}`);
        }
        const choices = data?.choices as Array<{ message?: Record<string, unknown> }> | undefined;
        const msg = choices?.[0]?.message;
        contentAcc =
          coerceMessageContentToString(msg?.content) ||
          coerceMessageContentToString(msg?.reasoning_content);
      } catch (err) {
        if (err instanceof Error && err.message.startsWith("上游视觉模型报错")) {
          throw err;
        }
      }
    }

    return contentAcc.trim() || reasoningAcc.trim();
  } catch (err) {
    if (timedOutReason) {
      throw new Error(`UPSTREAM_TIMEOUT: ${timedOutReason}`);
    }
    throw err;
  } finally {
    cleanup();
  }
}
