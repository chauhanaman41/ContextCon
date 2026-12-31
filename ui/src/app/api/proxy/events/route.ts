import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const API_BASE = process.env.QH_API_BASE_URL?.trim() || (process.env.VERCEL_ENV === "production"
  ? "https://quiet-hours-api.onrender.com/api/v1" : "http://127.0.0.1:8000/api/v1");
const LOOPBACK = new Set(["localhost", "127.0.0.1"]);

function allowedOriginList(): URL[] {
  if (process.env.VERCEL_ENV === "production") {
    return [new URL("https://quiet-hours-self.vercel.app")];
  }
  const raw = process.env.QH_ALLOWED_ORIGIN || "http://localhost:3000";
  return raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean)
    .map((s) => {
      try {
        return new URL(s);
      } catch {
        return null;
      }
    })
    .filter((u): u is URL => u !== null);
}

function isAllowedHost(hostHeader: string | null, list: URL[]): boolean {
  if (!hostHeader) return false;
  for (const configured of list) {
    if (hostHeader === configured.host) return true;
    if (!LOOPBACK.has(configured.hostname)) continue;
    const idx = hostHeader.lastIndexOf(":");
    const reqHost = idx > -1 ? hostHeader.slice(0, idx) : hostHeader;
    const reqPort = idx > -1 ? hostHeader.slice(idx + 1) : configured.protocol === "https:" ? "443" : "80";
    const cfgPort = configured.port || (configured.protocol === "https:" ? "443" : "80");
    if (LOOPBACK.has(reqHost) && reqPort === cfgPort) return true;
  }
  return false;
}

export async function GET(request: NextRequest) {
  const list = allowedOriginList();
  const primaryOrigin = list[0]?.origin || "http://localhost:3000";
  if (!isAllowedHost(request.headers.get("host"), list)) return new Response(null, { status: 403 });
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
  headers.set("Origin", primaryOrigin);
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
