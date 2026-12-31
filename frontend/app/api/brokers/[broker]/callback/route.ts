import { NextRequest, NextResponse } from "next/server";

const BROKERS = ["shoonya", "zerodha"] as const;
type Broker = (typeof BROKERS)[number];

function isBroker(value: string): value is Broker {
  return BROKERS.includes(value as Broker);
}

function dashboardRedirect(request: NextRequest, broker: string, result: string) {
  const target = new URL("/", request.url);
  target.searchParams.set("broker", broker);
  target.searchParams.set("connection", result);
  const response = NextResponse.redirect(target);
  response.cookies.set(`broker_oauth_state_${broker}`, "", {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: `/api/brokers/${broker}/callback`,
    maxAge: 0,
  });
  return response;
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ broker: string }> },
) {
  const { broker } = await context.params;
  if (!isBroker(broker)) {
    return NextResponse.json({ detail: "Unsupported broker" }, { status: 404 });
  }

  const cookieName = `broker_oauth_state_${broker}`;
  const cookieState = request.cookies.get(cookieName)?.value;
  const query = request.nextUrl.searchParams;
  const providerStatus = query.get("status");
  const code = query.get("code");
  const requestToken = query.get("request_token");
  const returnedState = query.get("state");

  const state =
    broker === "zerodha"
      ? returnedState && returnedState === cookieState
        ? returnedState
        : null
      : cookieState ?? null;

  const providerRejected =
    providerStatus !== null && providerStatus.toLowerCase() !== "success";
  if (
    !state ||
    providerRejected ||
    (broker === "shoonya" && !code) ||
    (broker === "zerodha" && !requestToken)
  ) {
    return dashboardRedirect(request, broker, "failed");
  }

  const base = process.env.BACKEND_API_URL?.replace(/\/$/, "");
  const token = process.env.BACKEND_ADMIN_TOKEN;
  if (!base || !token) {
    return dashboardRedirect(request, broker, "failed");
  }

  try {
    const payload =
      broker === "shoonya"
        ? { state, code }
        : { state, request_token: requestToken };
    const upstream = await fetch(`${base}/brokers/${broker}/callback`, {
      method: "POST",
      headers: {
        "X-Admin-Token": token,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      cache: "no-store",
    });

    if (!upstream.ok) {
      return dashboardRedirect(request, broker, "failed");
    }
    return dashboardRedirect(request, broker, "connected");
  } catch {
    return dashboardRedirect(request, broker, "failed");
  } finally {
    // Callback values are deliberately never copied to the browser URL or logs.
  }
}
