import { NextRequest, NextResponse } from "next/server";
import { request as httpRequest } from "node:http";
import { request as httpsRequest } from "node:https";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const API_BASE = process.env.QH_API_BASE_URL || "http://127.0.0.1:8000/api/v1";

// A real multi-agent plan can outlast fetch's response-header deadline.
// Keep a bounded wait and never automatically replay a mutation.
function workspacePost(target: string, headers: Headers, body: string) {
  return new Promise<NextResponse>((resolve, reject) => {
    const send = new URL(target).protocol === "https:" ? httpsRequest : httpRequest;
    const upstream = send(target, {
      method: "POST", headers: Object.fromEntries(headers),
      signal: AbortSignal.timeout(15 * 60_000),
    }, response => {
      const chunks: Buffer[] = [];
      response.on("data", chunk => chunks.push(chunk));
      response.on("error", reject);
      response.on("end", () => resolve(new NextResponse(Buffer.concat(chunks), {
        status: response.statusCode ?? 502,
        headers: {
          "Content-Type": response.headers["content-type"] || "application/json",
          "Cache-Control": "no-store",
        },
      })));
    });
    upstream.on("error", reject);
    upstream.end(body);
  });
}

async function proxyRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const origin = process.env.QH_ALLOWED_ORIGIN || "http://localhost:3000";
  if (request.headers.get("host") !== new URL(origin).host ||
      (request.method === "POST" && request.headers.get("origin") !== origin)) {
    return NextResponse.json({detail:"Untrusted dashboard origin"}, {status:403});
  }
  const token = process.env.QH_OPERATOR_TOKEN;
  if (!token) {
    return NextResponse.json(
      { detail: "Server-side QH_OPERATOR_TOKEN is not configured" },
      { status: 503 }
    );
  }
  const { path } = await context.params;
  const targetUrl = `${API_BASE}/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`;

  const headers = new Headers();
  headers.set("Authorization", `Bearer ${token}`);
  headers.set("Origin", process.env.QH_ALLOWED_ORIGIN || "http://localhost:3000");

  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("Content-Type", contentType);
  const idemKey = request.headers.get("idempotency-key");
  if (idemKey) headers.set("Idempotency-Key", idemKey);

  const body =
    request.method === "GET" || request.method === "HEAD"
      ? undefined
      : await request.text();

  try {
    if (request.method === "POST" && path.length === 1 && path[0] === "workspace") {
      return await workspacePost(targetUrl, headers, body ?? "");
    }
    const upstream = await fetch(targetUrl, {
      method: request.method,
      headers,
      body,
      cache: "no-store",
    });
    const text = await upstream.text();
    return new NextResponse(text, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("content-type") || "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "FastAPI backend at 127.0.0.1:8000 is unreachable" },
      { status: 503 }
    );
  }
}

export const GET = proxyRequest;
export const POST = proxyRequest;
