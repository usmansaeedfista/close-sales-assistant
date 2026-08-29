"use client";

import { useEffect, useRef, type KeyboardEvent } from "react";

export const MAX_MESSAGE_CHARS = 4000;

// Only surface the counter as the user approaches the limit.
const COUNTER_VISIBLE_FROM = MAX_MESSAGE_CHARS - 500;

type Props = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  isLoading: boolean;
};

export default function ChatComposer({
  value,
  onChange,
  onSubmit,
  onStop,
  isLoading,
}: Props) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const isTooLong = value.length > MAX_MESSAGE_CHARS;
  const canSend = value.trim() !== "" && !isTooLong && !isLoading;

  // Grow with content, but stop before the composer eats the conversation.
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [value]);

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends; Shift+Enter inserts a newline.
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (canSend) onSubmit();
    }
  }

  return (
    <div className="border-t border-slate-200/80 bg-white/85 backdrop-blur-md">
      <div className="mx-auto max-w-3xl px-4 py-3 sm:px-6 sm:py-4">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (canSend) onSubmit();
          }}
        >
          <div
            className={`flex items-end gap-2 rounded-2xl border bg-white p-2 shadow-sm transition focus-within:shadow-md ${
              isTooLong
                ? "border-red-300 focus-within:border-red-400"
                : "border-slate-300 focus-within:border-slate-400"
            }`}
          >
            <label htmlFor="chat-input" className="sr-only">
              Ask about your Close CRM
            </label>

            <textarea
              id="chat-input"
              ref={textareaRef}
              rows={1}
              value={value}
              onChange={(event) => onChange(event.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask about your Close CRM..."
              aria-invalid={isTooLong}
              aria-describedby={isTooLong ? "chat-input-error" : undefined}
              className="max-h-[200px] flex-1 resize-none self-center bg-transparent px-2.5 py-1.5 text-[15px] leading-relaxed text-slate-900 outline-none placeholder:text-slate-400"
            />

            {isLoading ? (
              <button
                type="button"
                onClick={onStop}
                aria-label="Stop generating the response"
                className="flex shrink-0 items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm font-medium text-slate-700 transition hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 focus-visible:ring-offset-2"
              >
                <span
                  aria-hidden="true"
                  className="h-2.5 w-2.5 rounded-[3px] bg-slate-700"
                />
                Stop
              </button>
            ) : (
              <button
                type="submit"
                disabled={!canSend}
                aria-label="Send message"
                className="flex shrink-0 items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2.5 text-sm font-medium text-white transition hover:bg-slate-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-400"
              >
                <svg
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="h-4 w-4"
                >
                  <path d="M5 12h14M12 5l7 7-7 7" />
                </svg>
                <span className="hidden sm:inline">Send</span>
              </button>
            )}
          </div>
        </form>

        <div className="mt-1.5 flex items-center justify-between gap-3 px-1">
          <p className="text-[11px] text-slate-400">
            <kbd className="font-sans font-medium text-slate-500">Enter</kbd> to
            send &middot;{" "}
            <kbd className="font-sans font-medium text-slate-500">
              Shift + Enter
            </kbd>{" "}
            for a new line
          </p>

          {value.length >= COUNTER_VISIBLE_FROM && (
            <p
              className={`shrink-0 text-[11px] tabular-nums ${
                isTooLong ? "font-medium text-red-600" : "text-slate-400"
              }`}
            >
              {value.length.toLocaleString()} / 4,000
            </p>
          )}
        </div>

        {isTooLong && (
          <p
            id="chat-input-error"
            role="alert"
            className="mt-1 px-1 text-sm text-red-700"
          >
            Your message is too long. Please keep it under 4,000 characters.
          </p>
        )}
      </div>
    </div>
  );
}
