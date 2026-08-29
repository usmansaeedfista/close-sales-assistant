import { NextResponse } from "next/server";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

export async function GET() {
  try {
    const upstream = await fetch(`${BACKEND_URL}/api/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    if (!upstream.ok) return NextResponse.json({ status: "down" });
    const data = await upstream.json();
    return NextResponse.json({ status: data?.status === "ok" ? "ok" : "starting" });
  } catch {
    return NextResponse.json({ status: "down" });
  }
}
