import { NextRequest, NextResponse } from "next/server";

import { hasValidDashboardSession, SESSION_COOKIE_NAME } from "@/lib/server-auth";

export async function GET(request: NextRequest) {
  const session = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!hasValidDashboardSession(session)) {
    return NextResponse.json({ detail: "Dashboard login required" }, { status: 401 });
  }

  const base = process.env.BACKEND_API_URL?.replace(/\/$/, "");
  const token = process.env.BACKEND_ADMIN_TOKEN;
  if (!base || !token) {
    return NextResponse.json({ detail: "Server-side backend configuration is missing" }, { status: 503 });
  }

  const params = new URLSearchParams();
  for (const key of ["source", "underlying", "instrument_type", "exchange", "query", "limit"]) {
    const value = request.nextUrl.searchParams.get(key);
    if (value) params.set(key, value);
  }
  if (!params.has("source")) {
    return NextResponse.json({ detail: "source is required" }, { status: 400 });
  }

  try {
    const response = await fetch(`${base}/instruments/search?${params.toString()}`, {
      headers: { "X-Admin-Token": token },
      cache: "no-store",
    });
    return NextResponse.json(await response.json(), {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json({ detail: "Instrument search service is unavailable" }, { status: 503 });
  }
}
