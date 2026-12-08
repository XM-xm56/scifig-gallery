import path from "node:path";
import { NextResponse } from "next/server";
import {
  CodedReconstructError,
  executeReconstructPipeline,
  fileExists,
  findClaudeBinary,
  resolveRepoRoot,
  type ReconstructRequestInput,
} from "@/lib/reconstruct-job-manager";

export const runtime = "nodejs";

export async function GET() {
  const repoRoot = resolveRepoRoot();
  const claudeBin = await findClaudeBinary();
  const pptSkill = await fileExists(
    path.join(repoRoot, ".agents", "skills", "recreate-scientific-figure", "SKILL.md")
  );
  const visioSkill = await fileExists(
    path.join(repoRoot, "skills", "Visiomaster", "SKILL.md")
  );

  return NextResponse.json({
    claudeInstalled: Boolean(claudeBin),
    claudePath: claudeBin,
    pptSkillReady: pptSkill,
    visioSkillReady: visioSkill,
  });
}

export async function POST(req: Request) {
  let body: ReconstructRequestInput;
  try {
    body = (await req.json()) as ReconstructRequestInput;
  } catch {
    return NextResponse.json({ error: "请求体不是有效 JSON" }, { status: 400 });
  }

  const imageBase64 = (body.imageBase64 || "").replace(/^data:[^;]+;base64,/, "").trim();
  if (!imageBase64) {
    return NextResponse.json({ error: "缺少待复刻图片数据" }, { status: 400 });
  }

  const encoder = new TextEncoder();

  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      let closed = false;
      const send = (event: string, data: Record<string, unknown>) => {
        if (closed) return;
        try {
          controller.enqueue(
            encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`)
          );
        } catch {
          closed = true;
        }
      };

      const heartbeat = setInterval(() => {
        if (!closed) {
          try {
            controller.enqueue(encoder.encode(": keepalive\n\n"));
          } catch {
            closed = true;
          }
        }
      }, 3000);

      const finish = () => {
        clearInterval(heartbeat);
        if (!closed) {
          closed = true;
          try {
            controller.close();
          } catch {
            // ignore
          }
        }
      };

      try {
        const donePayload = await executeReconstructPipeline(body, req.signal, {
          onStage: (stage, message) => send("stage", { stage, message }),
          onLog: (text) => send("log", { text }),
          onPreview: (pv) => send("preview", pv as unknown as Record<string, unknown>),
        });
        if (!req.signal.aborted) {
          send("done", donePayload as unknown as Record<string, unknown>);
        }
      } catch (err) {
        if (!req.signal.aborted) {
          const msg = (err instanceof Error ? err.message : String(err)).replace(
            /^UPSTREAM_TIMEOUT:\s*/,
            ""
          );
          const code = err instanceof CodedReconstructError ? err.code : undefined;
          send("error", code ? { error: msg, code } : { error: msg });
        }
      } finally {
        finish();
      }
    },
  });

  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });
}
