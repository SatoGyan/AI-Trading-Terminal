import { NextResponse } from "next/server";

export async function GET() {
  const base = process.env.BACKEND_API_URL?.replace(/\/$/, "");
  const token = process.env.BACKEND_ADMIN_TOKEN;
  if (!base || !token) {
    return NextResponse.json(
      { detail: "Server-side broker API configuration is missing" },
      { status: 503 },
    );
  }

  try {
    const response = await fetch(`${base}/brokers/status`, {
      headers: { "X-Admin-Token": token },
      cache: "no-store",
    });
    const body = await response.json();
    return NextResponse.json(body, { status: response.status });
  } catch {
    return NextResponse.json(
      { detail: "Broker status service is unavailable" },
      { status: 503 },
    );
  }
}
