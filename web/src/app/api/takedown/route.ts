import { NextResponse } from "next/server";

export async function POST(req: Request) {
  try {
    const body = await req.json();
    const { figure_id, paper_url, requester_name, requester_email, request_type, reason } = body;

    if (!paper_url || !requester_name || !requester_email || !reason) {
      return NextResponse.json({ error: "Missing required fields" }, { status: 400 });
    }

    const supabaseUrl = process.env.SUPABASE_URL?.trim();
    const supabaseKey =
      process.env.SUPABASE_SERVICE_ROLE_KEY?.trim() ||
      process.env.SUPABASE_ANON_KEY?.trim();

    if (supabaseUrl && supabaseKey) {
      const resp = await fetch(`${supabaseUrl.replace(/\/$/, "")}/rest/v1/takedown_requests`, {
        method: "POST",
        headers: {
          apikey: supabaseKey,
          Authorization: `Bearer ${supabaseKey}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          figure_id: figure_id || null,
          paper_url,
          requester_name,
          requester_email,
          request_type: request_type || "takedown",
          reason,
        }),
      });

      if (!resp.ok) {
        const errText = await resp.text();
        console.error("[SciFig] Failed to insert takedown_request:", errText);
        return NextResponse.json({ error: "Database insert failed" }, { status: 502 });
      }
    } else {
      console.info("[SciFig Local Mode] Takedown/Claim request received:", {
        figure_id,
        paper_url,
        requester_name,
        request_type,
      });
    }

    return NextResponse.json({ ok: true });
  } catch {
    return NextResponse.json({ error: "Invalid request payload" }, { status: 400 });
  }
}
