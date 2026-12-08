import { NextResponse } from "next/server";
import {
  subscribeBackgroundJob,
  type JobEventPacket,
} from "@/lib/reconstruct-job-manager";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(
  req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const encoder = new TextEncoder();

  // Check existence before creating stream
  const probe = await subscribeBackgroundJob(id, () => {});
  if (!probe) {
    return NextResponse.json({ error: "任务不存在或已过期" }, { status: 404 });
  }
  probe.unsubscribe();

  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      let closed = false;
      let unsubscribe: (() => void) | null = null;

      const sendPacket = (event: string, data: Record<string, unknown>) => {
        if (closed) return;
        try {
          controller.enqueue(
            encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`)
          );
        } catch {
          closed = true;
        }
      };

      const finish = () => {
        clearInterval(heartbeat);
        req.signal.removeEventListener("abort", onClientDisconnect);
        unsubscribe?.();
        unsubscribe = null;
        if (!closed) {
          closed = true;
          try {
            controller.close();
          } catch {
            // ignore
          }
        }
      };

      // NOTE: Client disconnecting from SSE ONLY detaches this listener —
      // it NEVER cancels or aborts the detached background job!
      const onClientDisconnect = () => {
        finish();
      };
      req.signal.addEventListener("abort", onClientDisconnect, { once: true });

      const heartbeat = setInterval(() => {
        if (!closed) {
          try {
            controller.enqueue(encoder.encode(": keepalive\n\n"));
          } catch {
            finish();
          }
        }
      }, 3000);

      const sub = await subscribeBackgroundJob(id, (packet: JobEventPacket) => {
        sendPacket(packet.event, packet.data);
        if (
          packet.event === "done" ||
          packet.event === "error" ||
          packet.event === "cancelled"
        ) {
          finish();
        }
      });

      if (!sub) {
        finish();
        return;
      }

      unsubscribe = sub.unsubscribe;
      sendPacket("snapshot", { snapshot: sub.snapshot });

      if (sub.snapshot.status !== "running") {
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
