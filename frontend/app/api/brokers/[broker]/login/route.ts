import { NextRequest, NextResponse } from "next/server";

import { hasValidDashboardSession, SESSION_COOKIE_NAME } from "@/lib/server-auth";

const BROKERS = ["shoonya", "zerodha"] as const;
type Broker = (typeof BROKERS)[number];

function isBroker(value: string): value is Broker {
  return BROKERS.includes(value as Broker);
}

function backendConfig() {
  const base = process.env.BACKEND_API_URL?.replace(/\/$/, "");
  const token = process.env.BACKEND_ADMIN_TOKEN;
  if (!base || !token) {
    throw new Error("Server-side broker API configuration is missing");
  }
  return { base, token };
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ broker: string }> },
) {
  const session = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!hasValidDashboardSession(session)) {
    return NextResponse.json({ detail: "Dashboard login required" }, { status: 401 });
  }

  const { broker } = await context.params;
  if (!isBroker(broker)) {
    return NextResponse.json({ detail: "Unsupported broker" }, { status: 404 });
  }

  const origin = request.headers.get("origin");
  if (!origin || new URL(origin).host !== request.headers.get("host")) {
    return NextResponse.json({ detail: "Cross-origin request denied" }, { status: 403 });
  }

  try {
    const { base, token } = backendConfig();
    const upstream = await fetch(`${base}/brokers/${broker}/login`, {
      method: "POST",
      headers: { "X-Admin-Token": token },
      cache: "no-store",
    });
    const payload = (await upstream.json()) as {
      authorization_url?: string;
      state?: string;
      expires_in?: number;
      detail?: string;
    };

    if (!upstream.ok || !payload.authorization_url || !payload.state) {
      return NextResponse.json(
        { detail: payload.detail ?? "Broker login could not be started" },
        { status: upstream.status || 502 },
      );
    }

    const response = NextResponse.json({
      authorization_url: payload.authorization_url,
      expires_in: payload.expires_in ?? 600,
    });
    response.cookies.set(`broker_oauth_state_${broker}`, payload.state, {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "lax",
      path: `/api/brokers/${broker}/callback`,
      maxAge: payload.expires_in ?? 600,
    });
    return response;
  } catch {
    return NextResponse.json(
      { detail: "Broker login service is unavailable" },
      { status: 503 },
    );
  }
}
