import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";

/**
 * Catch-all server-side proxy for agent API calls.
 * Keeps the agent internal URL hidden from the browser.
 * Browser requests /api/agent/health -> proxied to http://agent:8000/health
 *
 * Only whitelisted paths are forwarded — everything else is blocked.
 */
const AGENT_URL = process.env.AGENT_INTERNAL_URL || "http://agent:8000";
const AGENT_API_SECRET = process.env.AGENT_API_SECRET_KEY || "";

/** Allowed path prefixes that the browser may access via this proxy. */
const ALLOWED_PREFIXES = [
  "/health",
  "/vault/",
  "/vaults/",
  "/stats",
  "/benchmarks",
  "/webhooks",
  "/treasury",
  "/metrics",
  "/leaderboard",
  "/insurance/",
  "/insurance",
  "/governance/",
  "/governance",
  "/activity",
  "/backtest",
];

function isAllowed(path: string): boolean {
  return ALLOWED_PREFIXES.some((prefix) => path === prefix || path.startsWith(prefix));
}

// S-5 FIX: Shared proxy handler for both GET and POST methods.
async function proxyToAgent(
  request: NextRequest,
  { params }: { params: { path: string[] } }
) {
  const agentPath = "/" + params.path.join("/");

  if (!isAllowed(agentPath)) {
    return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  }

  const search = request.nextUrl.search || "";

  if (!AGENT_API_SECRET) {
    return NextResponse.json({ error: "AGENT_API_SECRET_KEY not configured on server" }, { status: 500 });
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15_000);
  try {
    const fetchOptions: RequestInit = {
      method: request.method,
      signal: controller.signal,
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        "x-api-key": AGENT_API_SECRET,
      },
    };

    if (request.method === "POST" || request.method === "PUT" || request.method === "PATCH") {
      const body = await request.text();
      if (body) fetchOptions.body = body;
    }

    const res = await fetch(`${AGENT_URL}${agentPath}${search}`, fetchOptions);

    if (!res.ok) {
      const text = await res.text();
      return NextResponse.json(
        { error: `Agent ${res.status}: ${text}` },
        { status: res.status }
      );
    }

    const data = await res.json();
    return NextResponse.json(data, {
      headers: {
        "Cache-Control": "no-store",
      },
    });
  } catch (e) {
    return NextResponse.json(
      { error: `Agent unreachable: ${e instanceof Error ? e.message : "unknown"}` },
      { status: 502 }
    );
  } finally {
    clearTimeout(timeout);
  }
}

export async function GET(
  request: NextRequest,
  context: { params: { path: string[] } }
) {
  return proxyToAgent(request, context);
}

export async function POST(
  request: NextRequest,
  context: { params: { path: string[] } }
) {
  return proxyToAgent(request, context);
}
