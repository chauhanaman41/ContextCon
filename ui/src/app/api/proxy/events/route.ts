import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const API_BASE = process.env.QH_API_BASE_URL || "http://127.0.0.1:8000/api/v1";

export async function GET(request: NextRequest) {
  const origin = new URL(process.env.QH_ALLOWED_ORIGIN || "http://localhost:3000");
  if (request.headers.get("host") !== origin.host) return new Response(null, {status:403});
  const token = process.env.QH_OPERATOR_TOKEN;
  if (!token) {
    return new Response(
      JSON.stringify({ detail: "Server-side QH_OPERATOR_TOKEN is not configured" }),
      { status: 503, headers: { "Content-Type": "application/json" } }
    );
  }
  const runId = request.nextUrl.searchParams.get("run_id") || "";
  const headers = new Headers();
  headers.set("Authorization", `Bearer ${token}`);
  headers.set("Origin", process.env.QH_ALLOWED_ORIGIN || "http://localhost:3000");
  const lastEventId = request.headers.get("last-event-id");
  if (lastEventId) headers.set("Last-Event-ID", lastEventId);

  try {
    const upstream = await fetch(
      `${API_BASE}/events?run_id=${encodeURIComponent(runId)}`,
      { headers, cache: "no-store" }
    );
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("content-type") || "text/event-stream",
        "Cache-Control": "no-cache, no-transform",
        Connection: "keep-alive",
      },
    });
  } catch {
    return new Response(
      JSON.stringify({ detail: "Event stream backend unavailable" }),
      { status: 503, headers: { "Content-Type": "application/json" } }
    );
  }
}
