import { NextRequest, NextResponse } from "next/server";
import { auth } from "@clerk/nextjs/server";
import { request as httpRequest } from "node:http";
import { request as httpsRequest } from "node:https";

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

function isAllowedOrigin(originHeader: string | null, list: URL[]): boolean {
  if (!originHeader) return false;
  for (const configured of list) {
    if (originHeader === configured.origin) return true;
    try {
      const parsed = new URL(originHeader);
      if (
        parsed.protocol === configured.protocol &&
        LOOPBACK.has(configured.hostname) &&
        LOOPBACK.has(parsed.hostname) &&
        (parsed.port || (parsed.protocol === "https:" ? "443" : "80")) ===
          (configured.port || (configured.protocol === "https:" ? "443" : "80"))
      ) {
        return true;
      }
    } catch {
      continue;
    }
  }
  return false;
}

// A real multi-agent plan can outlast fetch's response-header deadline.
// Keep a bounded wait and never automatically replay a mutation.
function workspacePost(target: string, headers: Headers, body: string) {
  return new Promise<NextResponse>((resolve, reject) => {
    const send = new URL(target).protocol === "https:" ? httpsRequest : httpRequest;
    const upstream = send(
      target,
      {
        method: "POST",
        headers: Object.fromEntries(headers),
        signal: AbortSignal.timeout(15 * 60_000),
      },
      (response) => {
        const chunks: Buffer[] = [];
        response.on("data", (chunk) => chunks.push(chunk));
        response.on("error", reject);
        response.on("end", () =>
          resolve(
            new NextResponse(Buffer.concat(chunks), {
              status: response.statusCode ?? 502,
              headers: {
                "Content-Type": response.headers["content-type"] || "application/json",
                "Cache-Control": "no-store",
              },
            })
          )
        );
      }
    );
    upstream.on("error", reject);
    upstream.end(body);
  });
}

async function resolveBearerToken(path: string[]): Promise<{ token: string | null; status: number; detail: string }> {
  const clerkEnabled = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY);
  const isWorkspaceRoute = path[0] === "workspace";
  if (clerkEnabled && isWorkspaceRoute) {
    const session = await auth();
    if (!session.userId) {
      return { token: null, status: 401, detail: "Sign in required to access your workspace." };
    }
    const jwt = await session.getToken();
    if (!jwt) {
      return { token: null, status: 401, detail: "Unable to issue Clerk session token. Please sign in again." };
    }
    return { token: jwt, status: 200, detail: "" };
  }
  const opToken = process.env.QH_OPERATOR_TOKEN;
  if (!opToken) {
    return { token: null, status: 503, detail: "Server-side QH_OPERATOR_TOKEN is not configured" };
  }
  return { token: opToken, status: 200, detail: "" };
}

async function proxyRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const list = allowedOriginList();
  const primaryOrigin = list[0]?.origin || "http://localhost:3000";
  if (
    !isAllowedHost(request.headers.get("host"), list) ||
    (request.method === "POST" && !isAllowedOrigin(request.headers.get("origin"), list))
  ) {
    return NextResponse.json({ detail: "Untrusted dashboard origin" }, { status: 403 });
  }
  const { path } = await context.params;
  const authResult = await resolveBearerToken(path);
  if (!authResult.token) {
    return NextResponse.json({ detail: authResult.detail }, { status: authResult.status });
  }
  const targetUrl = `${API_BASE}/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`;

  const headers = new Headers();
  headers.set("Authorization", `Bearer ${authResult.token}`);
  headers.set("Origin", primaryOrigin);

  const streaming = path.join("/")==="workspace/quiet" && request.method==="POST" &&
    request.headers.get("accept")==="application/x-ndjson";
  if(streaming)headers.set("Accept","application/x-ndjson");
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
      ...(streaming?{signal:request.signal}:{}),
      method: request.method,
      headers,
      body,
      cache: "no-store",
    });
    if(streaming && upstream.headers.get("content-type")?.startsWith("application/x-ndjson")){
      return new NextResponse(upstream.body,{status:upstream.status,headers:{
        "Content-Type":"application/x-ndjson","Cache-Control":"private, no-store, no-transform",
        "X-Accel-Buffering":"no"
      }});
    }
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
      { detail: "Backend API is unreachable. Confirm the FastAPI server is running and retry." },
      { status: 503 }
    );
  }
}

export const GET = proxyRequest;
export const POST = proxyRequest;
