/**
 * Resilient LLM / VLM JSON extractor & truncated-stream auto-repairer.
 * Handles:
 * 1. Content arrays returned by OpenAI-compatible multimodal gateways ([{type:"text", text:"..."}])
 * 2. Reasoning blocks (<think>...</think>) from DeepSeek / Qwen-QwQ / Gemini-Thinking
 * 3. Unclosed markdown code fences (```json ... EOF)
 * 4. Trailing commas, literal control characters inside strings, and mid-stream token truncation!
 */
export function coerceMessageContentToString(content: unknown): string {
  if (typeof content === "string") return content;
  if (Array.isArray(content)) {
    return content
      .map((part) => {
        if (typeof part === "string") return part;
        if (part && typeof part === "object" && "text" in part) {
          return String((part as { text?: unknown }).text ?? "");
        }
        return "";
      })
      .join("\n");
  }
  if (content && typeof content === "object" && "text" in content) {
    return String((content as { text?: unknown }).text ?? "");
  }
  return "";
}

function escapeRawControlCharsInStrings(src: string): string {
  let out = "";
  let inStr = false;
  let esc = false;
  for (let i = 0; i < src.length; i++) {
    const ch = src[i];
    if (esc) {
      out += ch;
      esc = false;
      continue;
    }
    if (ch === "\\") {
      out += ch;
      if (inStr) esc = true;
      continue;
    }
    if (ch === '"') {
      inStr = !inStr;
      out += ch;
      continue;
    }
    if (inStr) {
      if (ch === "\n") {
        out += "\\n";
        continue;
      }
      if (ch === "\r") {
        continue;
      }
      if (ch === "\t") {
        out += "\\t";
        continue;
      }
    }
    out += ch;
  }
  return out;
}

function repairTruncatedJson(candidate: string): string {
  const cleaned = escapeRawControlCharsInStrings(candidate)
    .replace(/,\s*([\]}])/g, "$1")
    .trim();

  // Fast path: if already valid up to last '}', try directly first
  const lastBrace = cleaned.lastIndexOf("}");
  if (lastBrace > 0) {
    const directSlice = cleaned.slice(0, lastBrace + 1);
    try {
      JSON.parse(directSlice);
      return directSlice;
    } catch {
      // Fall through to structural stack repair
    }
  }

  // Walk character-by-character from root '{', tracking bracket stack and last safe checkpoint
  // where an array element `{...}` inside a top-level array (`containers`, `connectors`, `texts`, etc.) completed.
  const stack: ("{" | "[")[] = [];
  let inStr = false;
  let esc = false;
  let lastSafeArrayItemEnd = -1;
  let safeStackSnapshot: ("{" | "[")[] = [];

  for (let i = 0; i < cleaned.length; i++) {
    const ch = cleaned[i];
    if (esc) {
      esc = false;
      continue;
    }
    if (ch === "\\") {
      if (inStr) esc = true;
      continue;
    }
    if (ch === '"') {
      inStr = !inStr;
      continue;
    }
    if (inStr) continue;

    if (ch === "{") {
      stack.push("{");
    } else if (ch === "[") {
      stack.push("[");
    } else if (ch === "}") {
      if (stack.length > 0 && stack[stack.length - 1] === "{") {
        stack.pop();
        // If we just closed an item object directly inside an array (e.g. root -> '[' -> '{...}')
        if (stack.length >= 2 && stack[stack.length - 1] === "[") {
          lastSafeArrayItemEnd = i;
          safeStackSnapshot = [...stack];
        }
      }
    } else if (ch === "]") {
      if (stack.length > 0 && stack[stack.length - 1] === "[") {
        stack.pop();
        if (stack.length === 1 && stack[0] === "{") {
          lastSafeArrayItemEnd = i;
          safeStackSnapshot = [...stack];
        }
      }
    }
  }

  if (lastSafeArrayItemEnd > 0) {
    let base = cleaned.slice(0, lastSafeArrayItemEnd + 1).replace(/,\s*$/, "");
    for (let s = safeStackSnapshot.length - 1; s >= 0; s--) {
      base += safeStackSnapshot[s] === "[" ? "]" : "}";
    }
    return base.replace(/,\s*([\]}])/g, "$1");
  }

  // Fallback: close open string and brackets from current position
  let tail = cleaned;
  if (inStr) tail += '"';
  tail = tail.replace(/[,:\s]+$/, "");
  for (let s = stack.length - 1; s >= 0; s--) {
    tail += stack[s] === "[" ? "]" : "}";
  }
  return tail.replace(/,\s*([\]}])/g, "$1");
}

export function parseAndRepairJsonObject(rawInput: unknown): Record<string, unknown> {
  const raw = coerceMessageContentToString(rawInput);
  // Strip <think>...</think> blocks if present
  const withoutThink = raw.replace(/<think>[\s\S]*?<\/think>/gi, "").trim();

  // Strip ```json fences even if the closing ``` was truncated
  const closedFence = withoutThink.match(/```(?:json)?\s*([\s\S]*?)```/i);
  const candidatePool = closedFence
    ? closedFence[1].trim()
    : withoutThink.replace(/^```(?:json)?\s*/i, "").trim();

  const firstBrace = candidatePool.indexOf("{");
  if (firstBrace === -1) {
    throw new Error(
      `模型未返回 JSON 数据（返回内容摘要: "${candidatePool.slice(0, 80) || "空"}"）`
    );
  }

  const fromBrace = candidatePool.slice(firstBrace);
  const repaired = repairTruncatedJson(fromBrace);
  return JSON.parse(repaired) as Record<string, unknown>;
}
