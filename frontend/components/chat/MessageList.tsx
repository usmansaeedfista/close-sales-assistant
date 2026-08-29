"use client";

import { useEffect, useRef } from "react";

import type { Message } from "@/lib/types";
import MessageBubble from "./MessageBubble";
import TypingIndicator from "./TypingIndicator";

type Props = {
  messages: Message[];
  isLoading: boolean;
  error: string | null;
  onRetry: () => void;
};

export default function MessageList({
  messages,
  isLoading,
  error,
  onRetry,
}: Props) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, isLoading, error]);

  return (
    <div className="space-y-6" role="log" aria-live="polite" aria-atomic="false">
      {messages.map((message) => (
        <MessageBubble key={message.id} message={message} />
      ))}

      {isLoading && (
        <article className="flex gap-3">
          <span
            aria-hidden="true"
            className="mt-6 grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-slate-900 text-[10px] font-semibold text-white"
          >
            CS
          </span>
          <div>
            <h2 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Close Sales Assistant
            </h2>
            <div className="flex w-fit items-center gap-3 rounded-2xl rounded-tl-md border border-slate-200 bg-white px-4 py-3 shadow-sm">
              <TypingIndicator />
              <span className="text-sm text-slate-500">Thinking...</span>
            </div>
          </div>
        </article>
      )}

      {error && (
        <div
          role="alert"
          className="flex gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3"
        >
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="mt-0.5 h-5 w-5 shrink-0 text-amber-600"
          >
            <path d="M12 9v4M12 17h.01M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
          </svg>
          <div className="min-w-0">
            <p className="text-sm leading-relaxed text-amber-900">{error}</p>
            <button
              type="button"
              onClick={onRetry}
              className="mt-2 rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-sm font-medium text-amber-900 transition hover:bg-amber-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-600 focus-visible:ring-offset-2"
            >
              Try again
            </button>
          </div>
        </div>
      )}

      <div ref={bottomRef} />
    </div>
  );
}
