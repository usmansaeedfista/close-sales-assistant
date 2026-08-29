"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ChatError, sendMessage } from "@/lib/api";
import type { Message } from "@/lib/types";
import ChatComposer from "./ChatComposer";
import ChatHeader from "./ChatHeader";
import EmptyState from "./EmptyState";
import MessageList from "./MessageList";

function createId() {
  return globalThis.crypto?.randomUUID?.() ?? String(Date.now() + Math.random());
}

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [connected, setConnected] = useState(false);

  // Tracks the in-flight request so Stop / retry can cancel it.
  const abortRef = useRef<AbortController | null>(null);
  // The question to resend if the user presses "Try again".
  const lastQuestionRef = useRef<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/health")
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!cancelled) setConnected(data?.status === "ok");
      })
      .catch(() => {
        if (!cancelled) setConnected(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const runQuestion = useCallback(
    async (question: string, history: Message[]) => {
      const controller = new AbortController();
      abortRef.current = controller;
      lastQuestionRef.current = question;

      setIsLoading(true);
      setError(null);

      try {
        const reply = await sendMessage(question, history, controller.signal);
        setMessages((prev) => [
          ...prev,
          { id: createId(), role: "assistant", content: reply },
        ]);
        lastQuestionRef.current = null;
      } catch (err) {
        // A user-initiated Stop is not an error state.
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(
          err instanceof ChatError
            ? err.message
            : "Something went wrong while processing your request. Please try again.",
        );
      } finally {
        if (abortRef.current === controller) abortRef.current = null;
        setIsLoading(false);
      }
    },
    [],
  );

  // Shared by the composer and the empty-state suggestions, so a suggested
  // prompt sends on click instead of only filling the input.
  function submitQuestion(raw: string) {
    const question = raw.trim();
    if (!question || isLoading) return;

    // History excludes the new question; the backend appends it itself.
    const history = messages;
    setMessages((prev) => [
      ...prev,
      { id: createId(), role: "user", content: question },
    ]);
    setInput("");
    void runQuestion(question, history);
  }

  function handleSubmit() {
    submitQuestion(input);
  }

  function handleStop() {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsLoading(false);
  }

  function handleRetry() {
    const question = lastQuestionRef.current;
    if (!question || isLoading) return;
    // Drop the trailing user message from the history we replay.
    const history = messages.slice(0, -1);
    void runQuestion(question, history);
  }

  const isEmpty = messages.length === 0 && !isLoading && !error;

  return (
    <div className="flex h-dvh flex-col bg-gradient-to-b from-slate-50 to-slate-100/70">
      <ChatHeader connected={connected} />

      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl px-4 py-6 sm:px-6 sm:py-8">
          {isEmpty ? (
            <EmptyState onSelect={submitQuestion} />
          ) : (
            <MessageList
              messages={messages}
              isLoading={isLoading}
              error={error}
              onRetry={handleRetry}
            />
          )}
        </div>
      </main>

      <ChatComposer
        value={input}
        onChange={setInput}
        onSubmit={handleSubmit}
        onStop={handleStop}
        isLoading={isLoading}
      />
    </div>
  );
}
