import { NextResponse } from "next/server";

// Server-side only. Deliberately not NEXT_PUBLIC_*, so the browser never sees it.
const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

// Agent runs make several model calls, so allow well over a normal API timeout.
const REQUEST_TIMEOUT_MS = 120_000;

const MAX_MESSAGE_CHARS = 4000;

export async function POST(request: Request) {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { message: "Please enter a message.", kind: "invalid" },
      { status: 400 },
    );
  }

  const { message, conversation } = (body ?? {}) as {
    message?: unknown;
    conversation?: unknown;
  };

  if (typeof message !== "string" || message.trim() === "") {
    return NextResponse.json(
      { message: "Please enter a message.", kind: "invalid" },
      { status: 400 },
    );
  }

  if (message.length > MAX_MESSAGE_CHARS) {
    return NextResponse.json(
      {
        message:
          "Your message is too long. Please keep it under 4,000 characters.",
        kind: "invalid",
      },
      { status: 400 },
    );
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const upstream = await fetch(`${BACKEND_URL}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        conversation: Array.isArray(conversation) ? conversation : [],
      }),
      signal: controller.signal,
    });

    if (!upstream.ok) {
      // Log server-side; return a generic message to the browser.
      console.error(`Backend responded ${upstream.status}`);
      return NextResponse.json(
        {
          message:
            "The assistant couldn't process that request. Please try again.",
        },
        { status: 502 },
      );
    }

    const data = await upstream.json();
    return NextResponse.json({
      message: String(data?.message ?? ""),
      kind: typeof data?.kind === "string" ? data.kind : "ok",
    });
  } catch (error) {
    console.error("Backend request failed:", error);
    return NextResponse.json(
      { message: "Unable to reach the assistant. Please try again." },
      { status: 502 },
    );
  } finally {
    clearTimeout(timeout);
  }
}
