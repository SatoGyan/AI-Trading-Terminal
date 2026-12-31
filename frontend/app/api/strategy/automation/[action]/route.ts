import { NextRequest, NextResponse } from "next/server";

import { hasValidDashboardSession, SESSION_COOKIE_NAME } from "@/lib/server-auth";

type Action = "status" | "signals" | "start" | "stop";

async function authorize(request: NextRequest) {
  const session = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!hasValidDashboardSession(session)) {
    return NextResponse.json({ detail: "Dashboard login required" }, { status: 401 });
  }
  const base = process.env.BACKEND_API_URL?.replace(/\/$/, "");
  const token = process.env.BACKEND_ADMIN_TOKEN;
  if (!base || !token) {
    return NextResponse.json(
      { detail: "Server-side backend configuration is missing" },
      { status: 503 },
    );
  }
  return { base, token };
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ action: string }> },
) {
  const auth = await authorize(request);
  if (auth instanceof NextResponse) return auth;

  const { action } = await context.params;
  if (action !== "status" && action !== "signals") {
    return NextResponse.json({ detail: "Unsupported strategy automation action" }, { status: 404 });
  }

  try {
    const response = await fetch(`${auth.base}/strategy/automation/${action}`, {
      headers: { "X-Admin-Token": auth.token },
      cache: "no-store",
    });
    return NextResponse.json(await response.json(), {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json(
      { detail: "Strategy automation service is unavailable" },
      { status: 503 },
    );
  }
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ action: string }> },
) {
  const auth = await authorize(request);
  if (auth instanceof NextResponse) return auth;

  const { action } = await context.params;
  if (action !== "start" && action !== "stop") {
    return NextResponse.json({ detail: "Unsupported strategy automation action" }, { status: 404 });
  }

  const origin = request.headers.get("origin");
  if (!origin || new URL(origin).host !== request.headers.get("host")) {
    return NextResponse.json({ detail: "Cross-origin request denied" }, { status: 403 });
  }

  try {
    const response = await fetch(`${auth.base}/strategy/automation/${action}`, {
      method: "POST",
      headers: { "X-Admin-Token": auth.token },
      cache: "no-store",
    });
    return NextResponse.json(await response.json(), {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json(
      { detail: "Strategy automation service is unavailable" },
      { status: 503 },
    );
  }
}
