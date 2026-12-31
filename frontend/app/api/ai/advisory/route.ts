import { NextRequest, NextResponse } from "next/server";

import { hasValidDashboardSession, SESSION_COOKIE_NAME } from "@/lib/server-auth";

export async function POST(request: NextRequest) {
  const session = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!hasValidDashboardSession(session)) {
    return NextResponse.json({ detail: "Dashboard login required" }, { status: 401 });
  }

  const base = process.env.BACKEND_API_URL?.replace(/\/$/, "");
  const token = process.env.BACKEND_ADMIN_TOKEN;
  if (!base || !token) {
    return NextResponse.json({ detail: "Server-side backend configuration is missing" }, { status: 503 });
  }

  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "A valid JSON payload is required" }, { status: 400 });
  }
  try {
    const response = await fetch(`${base}/ai/advisory`, {
      method: "POST",
      headers: { "X-Admin-Token": token, "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    return NextResponse.json(await response.json(), {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json({ detail: "AI advisory service is unavailable" }, { status: 503 });
  }
}
