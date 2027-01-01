import { NextRequest, NextResponse } from "next/server";

function dashboardRedirect(request: NextRequest, result: string) {
  const target = new URL("/", request.url);
  target.searchParams.set("broker", "zerodha");
  target.searchParams.set("connection", result);
  const response = NextResponse.redirect(target);
  response.cookies.set("broker_oauth_state_zerodha", "", {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/api/brokers/zerodha/callback",
    maxAge: 0,
  });
  return response;
}

export async function GET(request: NextRequest) {
  const cookieState = request.cookies.get("broker_oauth_state_zerodha")?.value;
  const query = request.nextUrl.searchParams;
  const requestToken = query.get("request_token");
  const returnedState = query.get("state");
  const providerStatus = query.get("status");

  if (
    !cookieState ||
    !returnedState ||
    returnedState !== cookieState ||
    !requestToken ||
    (providerStatus !== null && providerStatus.toLowerCase() !== "success")
  ) {
    return dashboardRedirect(request, "failed");
  }

  const base = process.env.BACKEND_API_URL?.replace(/\/$/, "");
  const token = process.env.BACKEND_ADMIN_TOKEN;
  if (!base || !token) return dashboardRedirect(request, "failed");

  try {
    const upstream = await fetch(`${base}/brokers/zerodha/callback`, {
      method: "POST",
      headers: {
        "X-Admin-Token": token,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ state: returnedState, request_token: requestToken }),
      cache: "no-store",
    });
    if (!upstream.ok) return dashboardRedirect(request, "failed");
    return dashboardRedirect(request, "connected");
  } catch {
    return dashboardRedirect(request, "failed");
  }
}
