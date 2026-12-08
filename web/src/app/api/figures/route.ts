import { NextResponse } from "next/server";
import { loadCatalogBundle } from "@/lib/repository";

export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const bundle = await loadCatalogBundle();

  // Fast 304 validation: 0 bytes transferred when catalog.json hasn't changed,
  // while immediately reflecting any review/reject edits because ETag tracks mtime+size!
  const ifNoneMatch = req.headers.get("if-none-match");
  if (ifNoneMatch && ifNoneMatch === bundle.etag) {
    return new NextResponse(null, {
      status: 304,
      headers: {
        ETag: bundle.etag,
        "Cache-Control": "no-cache",
      },
    });
  }

  // Always return uncompressed UTF-8 JSON bytes and let Next.js handle HTTP compression natively
  if (bundle.serializedJson) {
    return new NextResponse(new Uint8Array(bundle.serializedJson), {
      status: 200,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        ETag: bundle.etag,
        "Cache-Control": "no-cache",
      },
    });
  }

  return NextResponse.json(
    { figures: bundle.figures, dataMode: bundle.dataMode },
    {
      headers: {
        ETag: bundle.etag,
        "Cache-Control": "no-cache",
      },
    }
  );
}
