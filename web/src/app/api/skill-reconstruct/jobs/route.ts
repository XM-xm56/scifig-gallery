import { NextResponse } from "next/server";
import {
  createBackgroundJob,
  listBackgroundJobs,
  validateReconstructInput,
  type ReconstructRequestInput,
} from "@/lib/reconstruct-job-manager";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const { searchParams } = new URL(req.url);
  const includePreview = searchParams.get("includePreview") === "1";
  const jobs = await listBackgroundJobs(includePreview);
  return NextResponse.json({ jobs });
}

export async function POST(req: Request) {
  let body: ReconstructRequestInput;
  try {
    body = (await req.json()) as ReconstructRequestInput;
  } catch {
    return NextResponse.json({ error: "请求体不是有效 JSON" }, { status: 400 });
  }

  const errMsg = validateReconstructInput(body);
  if (errMsg) {
    return NextResponse.json({ error: errMsg }, { status: 400 });
  }

  const job = await createBackgroundJob(body);
  return NextResponse.json({ job }, { status: 202 });
}
