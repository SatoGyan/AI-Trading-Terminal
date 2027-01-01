import { NextRequest, NextResponse } from "next/server";

import { hasValidDashboardSession, SESSION_COOKIE_NAME } from "@/lib/server-auth";

export async function GET(request: NextRequest) {
  const session = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!hasValidDashboardSession(session)) {
    return NextResponse.json({ detail: "Dashboard login required" }, { status: 401 });
  }

  const source = request.nextUrl.searchParams.get("source");
  if (source !== "SHOONYA" && source !== "ZERODHA") {
    return NextResponse.json({ detail: "source must be SHOONYA or ZERODHA" }, { status: 400 });
  }

  const base = process.env.BACKEND_API_URL?.replace(/\/$/, "");
  const token = process.env.BACKEND_ADMIN_TOKEN;
  if (!base || !token) {
    return NextResponse.json(
      { detail: "Server-side backend configuration is missing" },
      { status: 503 },
    );
  }

  try {
    const response = await fetch(
      `${base}/instruments/feed-defaults?${new URLSearchParams({ source })}`,
      {
        headers: { "X-Admin-Token": token },
        cache: "no-store",
      },
    );
    return NextResponse.json(await response.json(), {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json(
      { detail: "Instrument feed defaults service is unavailable" },
      { status: 503 },
    );
  }
}
