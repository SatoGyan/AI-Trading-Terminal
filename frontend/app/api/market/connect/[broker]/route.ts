import { NextRequest, NextResponse } from "next/server";

import { hasValidDashboardSession, SESSION_COOKIE_NAME } from "@/lib/server-auth";

const BROKERS = ["shoonya", "zerodha"] as const;
type Broker = (typeof BROKERS)[number];

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ broker: string }> },
) {
  const session = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!hasValidDashboardSession(session)) {
    return NextResponse.json({ detail: "Dashboard login required" }, { status: 401 });
  }

  const { broker } = await context.params;
  if (!BROKERS.includes(broker as Broker)) {
    return NextResponse.json({ detail: "Unsupported broker" }, { status: 404 });
  }

  const base = process.env.BACKEND_API_URL?.replace(/\/$/, "");
  const token = process.env.BACKEND_ADMIN_TOKEN;
  if (!base || !token) {
    return NextResponse.json(
      { detail: "Server-side broker API configuration is missing" },
      { status: 503 },
    );
  }

  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return NextResponse.json({ detail: "A valid JSON payload is required" }, { status: 400 });
  }

  try {
    const response = await fetch(`${base}/market/connect/${broker}`, {
      method: "POST",
      headers: {
        "X-Admin-Token": token,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const body = await response.json();
    return NextResponse.json(body, { status: response.status });
  } catch {
    return NextResponse.json(
      { detail: "Market feed service is unavailable" },
      { status: 503 },
    );
  }
}
