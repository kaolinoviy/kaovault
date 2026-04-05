import crypto from "crypto";
import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";

/**
 * Server-side proxy for /agent/trigger.
 * The API secret key is kept on the server — never exposed to the browser.
 */
const RATE_WINDOW_MS = 60_000;
const RATE_LIMIT_PER_WINDOW = 3;
const hitBuckets = new Map<string, number[]>();

function timingSafeEqual(a: string, b: string): boolean {
  const left = Buffer.from(a);
  const right = Buffer.from(b);
  if (left.length !== right.length) return false;
  return crypto.timingSafeEqual(left, right);
}

function getClientIp(request: NextRequest): string {
  const realIp = request.headers.get("x-real-ip")?.trim();
  if (realIp) return realIp;

  const forwarded = request.headers.get("x-forwarded-for");
  if (forwarded) {
    const first = forwarded.split(",")[0]?.trim();
    if (first) return first;
  }

  const host = request.headers.get("host")?.toLowerCase() || "";
  if (host.startsWith("localhost") || host.startsWith("127.0.0.1")) {
    return "127.0.0.1";
  }

  return "unknown";
}

function isLoopback(ip: string): boolean {
  return ip === "127.0.0.1" || ip === "::1" || ip === "localhost";
}

function isTrustedOrigin(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return true;

  const host =
    request.headers.get("x-forwarded-host") ||
    request.headers.get("host");
  if (!host) return false;

  try {
    const originUrl = new URL(origin);
    return originUrl.host === host;
  } catch {
    return false;
  }
}

function isRateLimited(ip: string): boolean {
  const now = Date.now();
  const existing = hitBuckets.get(ip) || [];
  const fresh = existing.filter((ts) => now - ts < RATE_WINDOW_MS);
  if (fresh.length >= RATE_LIMIT_PER_WINDOW) {
    hitBuckets.set(ip, fresh);
    return true;
  }
  fresh.push(now);
  hitBuckets.set(ip, fresh);
  return false;
}

export async function POST(request: NextRequest) {
  const agentUrl = process.env.AGENT_INTERNAL_URL || "http://agent:8000";
  const apiKey = process.env.AGENT_API_SECRET_KEY || "";
  const allowPublicTrigger = (process.env.ALLOW_PUBLIC_TRIGGER || "false").toLowerCase() === "true";
  const triggerAdminToken = process.env.TRIGGER_ADMIN_TOKEN || "";
  const clientIp = getClientIp(request);

  if (!isTrustedOrigin(request)) {
    return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  }

  if (!allowPublicTrigger && !isLoopback(clientIp)) {
    return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  }

  if (triggerAdminToken) {
    const providedToken = request.headers.get("x-trigger-token") || "";
    if (!providedToken || !timingSafeEqual(providedToken, triggerAdminToken)) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }
  }

  if (isRateLimited(clientIp)) {
    return NextResponse.json({ error: "Too Many Requests" }, { status: 429 });
  }

  if (!apiKey) {
    return NextResponse.json(
      { error: "AGENT_API_SECRET_KEY not configured on server" },
      { status: 500 }
    );
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15_000);
  try {
    const res = await fetch(`${agentUrl}/agent/trigger`, {
      method: "POST",
      signal: controller.signal,
      cache: "no-store",
      headers: {
        "x-api-key": apiKey,
        "Content-Type": "application/json",
      },
    });

    if (!res.ok) {
      const text = await res.text();
      return NextResponse.json(
        { error: `Agent returned ${res.status}: ${text}` },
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
      { error: `Failed to reach agent: ${e instanceof Error ? e.message : "unknown"}` },
      { status: 502 }
    );
  } finally {
    clearTimeout(timeout);
  }
}
