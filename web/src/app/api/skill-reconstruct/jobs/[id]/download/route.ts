import fs from "node:fs/promises";
import { NextResponse } from "next/server";
import { resolveJobDownloadFile } from "@/lib/reconstruct-job-manager";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(
  _req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const info = await resolveJobDownloadFile(id);
  if (!info) {
    return NextResponse.json(
      { error: "成品文件尚未生成或已被清理" },
      { status: 404 }
    );
  }

  const fileBuf = await fs.readFile(info.filePath);
  const mimeType =
    info.target === "ppt"
      ? "application/vnd.openxmlformats-officedocument.presentationml.presentation"
      : "application/vnd.ms-visio.drawing.main+xml";

  const encodedName = encodeURIComponent(info.fileName);
  const asciiFallback = info.fileName.replace(/[^\x20-\x7E]/g, "_");

  return new Response(fileBuf, {
    headers: {
      "Content-Type": mimeType,
      "Content-Disposition": `attachment; filename="${asciiFallback}"; filename*=UTF-8''${encodedName}`,
      "Content-Length": String(fileBuf.byteLength),
      "Cache-Control": "no-store",
    },
  });
}
