import { NextRequest, NextResponse } from "next/server";

import { hasValidDashboardSession, SESSION_COOKIE_NAME } from "@/lib/server-auth";

async function authorize(request: NextRequest) {
  const session = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!hasValidDashboardSession(session)) {
    return { error: NextResponse.json({ detail: "Dashboard login required" }, { status: 401 }) };
  }
  const base = process.env.BACKEND_API_URL?.replace(/\/$/, "");
  const token = process.env.BACKEND_ADMIN_TOKEN;
  if (!base || !token) {
    return { error: NextResponse.json({ detail: "Server-side backend configuration is missing" }, { status: 503 }) };
  }
  return { base, token };
}

export async function GET(request: NextRequest) {
  const auth = await authorize(request);
  if ("error" in auth) return auth.error;
  const params = new URLSearchParams();
  const status = request.nextUrl.searchParams.get("status");
  const limit = request.nextUrl.searchParams.get("limit");
  if (status === "OPEN" || status === "CLOSED") params.set("status", status);
  if (limit && /^[1-9][0-9]{0,2}$/.test(limit)) params.set("limit", limit);
  try {
    const suffix = params.size ? `?${params.toString()}` : "";
    const response = await fetch(`${auth.base}/paper/trades${suffix}`, {
      headers: { "X-Admin-Token": auth.token },
      cache: "no-store",
    });
    return NextResponse.json(await response.json(), {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json({ detail: "PAPER trading service is unavailable" }, { status: 503 });
  }
}

export async function POST(request: NextRequest) {
  const auth = await authorize(request);
  if ("error" in auth) return auth.error;
  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "A valid JSON payload is required" }, { status: 400 });
  }
  try {
    const response = await fetch(`${auth.base}/paper/trades`, {
      method: "POST",
      headers: { "X-Admin-Token": auth.token, "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    return NextResponse.json(await response.json(), {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json({ detail: "PAPER trading service is unavailable" }, { status: 503 });
  }
}
