import { NextResponse } from "next/server";
import {
  cancelOrDeleteBackgroundJob,
  getBackgroundJob,
} from "@/lib/reconstruct-job-manager";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(
  req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const { searchParams } = new URL(req.url);
  const includePreview = searchParams.get("includePreview") !== "0";
  const job = await getBackgroundJob(id, includePreview);
  if (!job) {
    return NextResponse.json({ error: "任务不存在或已过期" }, { status: 404 });
  }
  return NextResponse.json({ job });
}

export async function DELETE(
  _req: Request,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const res = await cancelOrDeleteBackgroundJob(id);
  if (res.action === "not_found") {
    return NextResponse.json({ error: "任务不存在" }, { status: 404 });
  }
  return NextResponse.json(res);
}
