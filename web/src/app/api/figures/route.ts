import { NextResponse } from "next/server";
import { loadAllFigures } from "@/lib/repository";

export const dynamic = "force-dynamic";

export async function GET() {
  const result = await loadAllFigures();
  return NextResponse.json(result, {
    headers: {
      "Cache-Control": "no-store",
    },
  });
}
