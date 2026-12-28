import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const API_BASE = process.env.QH_API_BASE_URL || "http://127.0.0.1:8000/api/v1";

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
