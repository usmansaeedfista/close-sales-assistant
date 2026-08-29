import type { Message } from "./types";

/** User-facing error text. Backend detail never reaches the browser. */
export class ChatError extends Error {}

/**
 * Send one question to the backend and return the assistant's reply.
 *
 * Calls this app's own /api/chat route, which proxies to the agent backend.
 * The browser never learns the backend URL and never holds any API key.
 */
export async function sendMessage(
  message: string,
  conversation: Message[],
  signal?: AbortSignal,
): Promise<string> {
  let response: Response;

  try {
    response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        conversation: conversation.map(({ role, content }) => ({ role, content })),
      }),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ChatError("Unable to reach the assistant. Please try again.");
  }

  if (!response.ok) {
    // The backend and the proxy both answer errors in the same {message, kind}
    // shape, and every one of those messages is a fixed, user-safe string.
    // Prefer it: it says which failure this was. Fall back to the generic line
    // only when there is no readable body.
    let reason: unknown;
    try {
      ({ message: reason } = (await response.json()) as { message?: unknown });
    } catch {
      reason = undefined;
    }

    throw new ChatError(
      typeof reason === "string" && reason.trim() !== ""
        ? reason
        : "The assistant couldn't process that request. Please try again.",
    );
  }

  let data: unknown;
  try {
    data = await response.json();
  } catch {
    throw new ChatError(
      "The assistant couldn't process that request. Please try again.",
    );
  }

  const { message: reply, kind } = (data ?? {}) as {
    message?: unknown;
    kind?: unknown;
  };

  if (typeof reply !== "string" || reply.trim() === "") {
    throw new ChatError(
      "The assistant couldn't process that request. Please try again.",
    );
  }

  // The backend answers 200 even for handled failures, and marks them with a
  // kind. Anything other than "ok" is an error, not an assistant reply.
  if (kind !== undefined && kind !== "ok") {
    throw new ChatError(reply);
  }

  return reply;
}
