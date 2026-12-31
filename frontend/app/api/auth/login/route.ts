import { NextRequest, NextResponse } from "next/server";

import {
  issueDashboardSession,
  SESSION_COOKIE_NAME,
  verifyDashboardPassword,
} from "@/lib/server-auth";

export async function POST(request: NextRequest) {
  const origin = request.headers.get("origin");
  if (!origin || new URL(origin).host !== request.headers.get("host")) {
    return NextResponse.json({ detail: "Cross-origin request denied" }, { status: 403 });
  }

  try {
    const body = (await request.json()) as { password?: unknown };
    if (typeof body.password !== "string" || !verifyDashboardPassword(body.password)) {
      return NextResponse.json({ detail: "Invalid dashboard password" }, { status: 401 });
    }

    const response = NextResponse.json({ authenticated: true });
    response.cookies.set(SESSION_COOKIE_NAME, issueDashboardSession(), {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "strict",
      path: "/",
      maxAge: 8 * 60 * 60,
    });
    return response;
  } catch {
    return NextResponse.json(
      { detail: "Dashboard authentication is not configured" },
      { status: 503 },
    );
  }
}
